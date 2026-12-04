# Lake Verity redesign: pipeline

Measurements of the stock map, and how the Nitro files for the redesign are generated. All tools are project-owned,
standard-library Python in `tools/lake_verity/`. The exception is `blender_preview.py`, which runs inside Blender.
Nothing here needs the ROM toolchain.

## 1. What the map is made of

Lake Verity is map matrix 102 (`m_dun2702_`), a 3x2 grid of chunks:

```
537 538 539
540 541 542
```

539 and 542 are forest filler. The lake and the island sit on the corner where 537, 538, 540 and 541 meet
(tile 32,32). No other matrix uses these chunks.

Each `res/field/maps/data/map_data_NNN.bin` is four u32 sizes followed by four sections:

1. permissions: 0x800 bytes
2. props
3. NSBMD terrain model
4. BDHC height data

The repo stores the sections uncompressed. The build LZ10-compresses the model.

| chunk | props | NSBMD | BDHC | polys (tri/quad) | verts sent | materials | notes |
|---|---|---|---|---|---|---|---|
| 537 | 0x30 | 31004 | 0x256 | 718 | 2292 | 9 | forest + NW shore |
| 538 | 0x30 | 31872 | 0x224 | 737 | 2374 | 10 | forest + NE shore |
| 540 | 0x30 | 39384 | 0x312 | 888 | 2986 | 14 | forest + SW shore, grass |
| 541 | 0x30 | 43704 | 0x2fa | 977 (170/807) | 3314 | 19 | SE shore, hut island, exit |

- `python3 tools/lake_verity/nsbmd.py info <map_data or nsbmd>` prints the full model breakdown.
- `python3 tools/lake_verity/mapdata.py info <map_data>` prints the sections, props and BDHC plates.

### Terrain model (NSBMD)

- Each chunk has one model (`m_dun2702_01_01c` in 541) with one node ("polySurface1") and one shape per material.
- Each model has an empty TEX0. Textures come from the area's texture set.
- posScale is 64 (`pos_scale` 0x40000). A vertex is fx16 / 4096 * 64 world units.
- The origin is the chunk centre. Chunk-local world x = (tile x - 16) * 16.
- Shapes carry normals and texcoords only (shape flag 0x5). There are no vertex colours.
- The GX display lists use every vertex format. The encoder chooses the shortest one, the same way stock does:
  - VTX_XY / XZ / YZ when one coordinate repeats;
  - VTX_10 when all coordinates are multiples of 64;
  - otherwise VTX_16.

  Strips: 23 (quad strip) and 24/25 in the command histogram.

Stock materials, all of them:

| field | value | meaning |
|---|---|---|
| poly_attr | 0x001f8081 | light 0 on, back faces culled, fog, alpha 31, polygon ID 0 |
| diff_amb | 0x7fffe739 | |
| spec_emi | 0 | |
| flag | 0x1fce | |
| tex_image_param | 0x30000 (fenter: 0) | only the repeat bits; size and format are filled in when bound |

**Lighting (this differs from PLAN.md).**
- The map materials are lit.
- `land_data.c` calls `AreaLight_UseGlobalModelAttributes`, so every map model takes the area light's global
  diffuse, ambient, specular and emission colours, and follows the time-of-day light.
- On the DS, a NORMAL command recomputes the vertex colour from the lights and overrides any COLOR command.
- So baked vertex colours only show on materials with lighting off (`lights=0`), in shapes without normals.
- Those materials do not change with time of day. That is the price of baked AO.
- A mixed approach works: bake onto the castle and props and leave the grass lit. The writer supports both, per
  material.

### Props (map props = build models)

- Every chunk has exactly one prop: build_model **311 `l_lake`**.
  - It is the lake surface: 16 quads, 40 vertices, posScale 64, its own 1184-byte TEX0 (`l_lake` 32x32 a5i3, so the translucency comes from texel alpha).
  - Placed at (0, 16, 0) world, relative to each chunk centre. Its vertices are at y -8, so **the water surface is
    at world y 8**, half a tile below the shore.
- The area's preload list (area_build 58) is [311, 72 `bomb_mark`, 74 `l_lake_l4`].
- **The water animation comes from the prop, not from fldtanime.**
  - `bm_anime_list` members 311 and 74 both point at `bm_anime` 19, a BTA0 texture-SRT animation (UV scroll).
  - None of the chunk textures are in `fldtanime.narc` member 0.
- **To keep animated water, keep the `l_lake` prop in all four chunks.** Island geometry sits on top of it (the
  island top is at world y 16 or higher).
- The redesign adds one prop: the stock Distortion World portal, build model **581 `d5_ana_pl`** from distorted
  Spear Pillar, in chunk 538 over the launchpad (section 5, "The portal"). Lake Verity therefore has its own area
  0x4D with props list 71 = [311, 72, 74, 581] (`tools/lake_verity/stock_portal.py`).

fldtanime is the other mechanism, used by texture-name match:
- member 0 = {char name[16]; u8 frames[18][2]} entries;
- member index+1 is an NSBTX of frames, copied over the texture's texels;
- stock names include `asasea`, `hamabe`, `lakep.1`, `searock`, `dun_sea`;
- `tools/coronet_lava/add_lava_anim.py` shows how to append an entry.

It can animate new textures, such as torch flames, by giving them a new name and adding an entry.

### The hut / Verity Cavern entrance

- The hut is chunk 541 terrain geometry (materials `dhole_lm1`, `fenter_lm6`, `criffp*`), not a prop.
- Its island is tiles x 29..35, z 32..34, plus the hill.
- The graybox removes it by dropping those faces.

### Texture set

- Area 62 = (props list 58, texture set 61, light 0).
- **Area 62 is shared.** Map headers SENDOFF_SPRING, LAKE_VERITY_LOW_WATER, LAKE_VERITY, LAKE_VALOR_DRAINED and
  LAKE_VALOR all use it.
- Consequences:
  - Textures may be **appended** to set 61. Stock textures must not be removed or renamed, or the other lakes
    break.
  - Alternatively, give Lake Verity its own area (section 6).

Set 61 (`res/field/maps/texture_sets/map_texture_set_061.nsbtx`):
- 62 textures (49 pltt16, 3 pltt4, 9 a3i5, 1 a5i3); the 4 lake chunks use 19 of them.
- 43008 bytes texel data + 1312 bytes palettes = 44320 bytes of VRAM.
- The field uploads the whole set.

Map texture sets across the game, for scale:

| set | VRAM |
|---|---|
| largest: 048 | 76416 |
| 072 | 62992 |
| 009 | 53520 |
| smallest: 050 | 384 |

The map set shares GX_VRAM_TEX_01_AB (256 KB) with the prop textures and the overworld sprites, so **76 KB
(set 048) is the largest proven-safe size**. The redesign may grow set 61 by about 30 KB without going past
stock precedent.

- Decoded set 61: `~/Documents/Lake Verity Update/pipeline_checks/texset61/` (PNG + JSON per texture).
- Contact sheet: `texset61_sheet.png`.

### Units, heights, collision

- 1 tile = 16 world units = FX32_CONST(16). A chunk is 32 x 32 tiles = 512 x 512 world units.
- BDHC:
  - Coordinates are chunk-centred (-256..256). A tile centre is lx * 16 + 8 - 256.
  - Stock values: shore, ground and forest at world y **16**; water (surf) at **8**; lakebed decoration down to
    -48.
  - Edge plates overhang to x = +-272 at y 0.
  - The lookup is `-(nx*x + nz*z + d) / ny`, using FX_Mul rounding and FX_Div. It returns the candidate closest
    to the object's current height, with up to 10 candidates. `mapdata.height_at` is a port of it.
- **Layout and mesh.json heights:**
  - `h` = (world y - 16) / 16, so shore = 0, stock water = -0.5, and a 4-tile wall top is at world y 80.
  - layout.py used to put water at h 0. That was a bug: stock water is at -0.5. It is fixed now (`WATER_H`).
    With the fix, every tile outside the island matches the stock BDHC height at its tile centre (3730 of 3730
    tiles).
- Permissions: 32 x 32 u16, [z][x], as in layout.py. Low byte is the behaviour; 0x8000 is blocked.

### DS limits

| limit | value |
|---|---|
| geometry engine, per frame, whole scene | 2048 polygons, 6144 vertices |
| map model heap buffer (`land_data.c`), per chunk, uncompressed | 0xF000 = 61440 bytes |
| BDHC buffer (`BDHC_BUFFER_SIZE`), per chunk | 0x9000 bytes |
| BDHC height candidates per lookup | 10 |

- The field shows up to 4 chunks at once.
- The limits count polygons after clipping: off-screen polygons are rejected by the geometry engine and don't use
  polygon RAM, but they still cost geometry time.
- The stock worst case on screen is roughly 541 + 540 = 1865 polygons if both were fully visible. In practice the
  camera only sees about 15 x 11 tiles, so most of that is clipped.
- Budget: **a chunk should stay at or below about 1000 polygons and 45 KB of model** (stock 541 is 977 and
  43704).
- Anything in the camera view at the same time as the castle counts toward the 2048 limit. Castle, 541 and 540
  terrain are all in view together.
- The builders check the real on-screen count per camera position (`assemble.camera_polys`, section 3). The
  per-chunk figures above are only soft warnings, and 0xF000 is the hard limit.

### Field camera

CAMERA_TYPE_ZOOMED_IN (field_camera.c):

| parameter | value |
|---|---|
| distance | 515.456 world units = 32.2 tiles |
| pitch | -54.657 degrees |
| perspective FOV parameter | 10.459 degrees (half-angle; about 20.9 degrees vertical) |
| screen | 256 x 192 |

It shows about 15 x 11 tiles around the player. `blender_preview.py --views game` uses this camera.

## 2. Tools

| file | what it does |
|---|---|
| `nsbmd.py` | NSBMD (BMD0/MDL0) reader and writer. It decodes and encodes GX display lists (stock lists re-encode byte-identically), SBC, materials and dictionaries. `make_model` / `make_material` / `make_poly_attr` build models from primitives; `faces_to_prims` chains quads into quad strips; `model_to_mesh` exports to mesh.json. CLI: `info`, `dump`. |
| `nsbtx.py` | TEX0 / NSBTX reader and writer: pltt4, pltt16, pltt256, a3i5, a5i3, direct, and 4x4 (simple encoder), with VRAM accounting. CLI: `info`, `decode`, `build`. |
| `mapdata.py` | map_data packer; permissions, props and BDHC readers and writers; BDHC builder from plates; the height lookup port. |
| `png.py` | PNG reader and writer, no PIL. |
| `dump_stock.py` | Dumps chunks 537/538/540/541, their props and all their textures to mesh.json + PNG. |
| `blender_preview.py` | Blender 5 script: loads mesh.json files and textures, renders a top-down orthographic view and the in-game camera view. |
| `compare_layout.py` | Draws [layout colours / render / render tinted where the layout differs from stock] side by side. |
| `layout.py` | The tile contract (owned by the plan): collision, height and kind per tile. |
| `collision.py` | Permissions and BDHC from layout.py: flat plates merged on a half-tile grid, one sloped plate per chunk for the stair. `check` compares any BDHC against the layout at every tile centre. |
| `assemble.py` | Chunk assembly library: stock terrain (read from git at `STOCK_REV`, so regenerated chunks never feed back), `cut_stock` (drops the footprint), `merge`, `split_by_chunk`, `build_chunk` (model + stock props + layout permissions/BDHC -> map_data), `texture_table` (set-61 sizes and palettes), `check_budgets`. |
| `build_graybox.py` | Writes the graybox map_data 537/538/540/541 (section 4). |
| `build_art.py` | Assembles the art agent's `assets/` into map_data, set 61 and fldtanime (section 5). Dry run unless `--write`. |
| `roundtrip.py` | All round-trip and consistency checks (section 7). |
| `portal_ring.py` | The launchpad ring prop (`assets/portal_ring.mesh.json`) from the Forma model `forma/portal_ring.forma` ("The launchpad ring" below). `--check` compares with the checked-in asset. |
| `stock_portal.py` | Lake Verity's own area for the stock Spear Pillar portal: area_build / areabm_texset entry 71 and area_data entry 0x4D; checks the map header. Dry run unless `--write`; `--preview DIR` decodes the placed prop and its textures for `blender_preview.py`. |

Stock dumps and renders are in `~/Documents/Lake Verity Update/pipeline_checks/`:

| file | contents |
|---|---|
| `stock/chunk_NNN.mesh.json` | terrain (`positions` absolute, `positions_local` chunk tiles) |
| `stock/chunk_NNN_props.mesh.json` | the l_lake prop, placed |
| `stock/textures/` | textures |
| `stock_top.png` | top-down, x 4..63, z 10..59 (the `layout.py --ascii` window), 8 px per tile |
| `stock_game.png` | in-game camera over the stock hut |
| `stock_vs_stockgrid.png` | render vs the stock collision grid: tiles line up exactly, confirming the axes and origin |
| `stock_vs_layout.png` | render vs the redesigned layout |

Re-run:

```
python3 tools/lake_verity/dump_stock.py
S=~/Documents/Lake\ Verity\ Update/pipeline_checks/stock
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P tools/lake_verity/blender_preview.py -- \
    --tex "$S/textures" --target 32,33 --out "$S/../stock" "$S"/chunk_5*.mesh.json
python3 tools/lake_verity/compare_layout.py "$S/../stock_top.png" "$S/../stock_vs_layout.png"
```

## 3. Running everything

Run everything from the repo root with the system `python3` (no numpy or PIL). None of these commands build the ROM.

```
# checks, about 1 s. --generated also checks the checked-in chunks against the layout
python3 tools/lake_verity/roundtrip.py --generated

# gameplay-facing collision: permissions + BDHC per chunk, compared with layout.py
python3 tools/lake_verity/collision.py

# Lake Verity's own area (props list 71 with the stock portal, area 0x4D); idempotent
python3 tools/lake_verity/stock_portal.py --write

# the launchpad ring prop from its Forma model (runs `npx -y forma-3d@0.4.5`; --obj FILE uses an existing export)
python3 tools/lake_verity/portal_ring.py

# final chunks: stock terrain + the art's castle island, castle, bridge and launchpad ring, plus the stock portal
# prop in 538.
# Dry run first; --write writes map_data 537/538/540/541, set 61 and fldtanime.narc.
# --art-terrain uses the art's full chunk terrain instead (the older look, commit 488d1159d)
python3 tools/lake_verity/build_art.py --preview /tmp/lv/art
python3 tools/lake_verity/build_art.py --write

# or the graybox instead of the art (overwrites the same 4 chunks; set 61 is not touched)
python3 tools/lake_verity/build_graybox.py --preview /tmp/lv/gb

# preview of what was written (the --preview files are decoded from the written NSBMD)
P="$HOME/Documents/Lake Verity Update/pipeline_checks"
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P tools/lake_verity/blender_preview.py -- \
    --tex tools/lake_verity/assets/textures --tex "$P/stock/textures" --tex "$P/texset61" \
    --out "$P/art_stockterrain" --views top,game --target 32,31 \
    /tmp/lv/art/chunk_537.mesh.json /tmp/lv/art/chunk_538.mesh.json \
    /tmp/lv/art/chunk_540.mesh.json /tmp/lv/art/chunk_541.mesh.json \
    "$P"/stock/chunk_5{37,38,40,41}_props.mesh.json      # the l_lake water, decoded by dump_stock.py
python3 tools/lake_verity/compare_layout.py "$P/art_stockterrain_top.png" "$P/art_stockterrain_vs_layout.png"

# the terrace with the stock portal (static pose)
python3 tools/lake_verity/stock_portal.py --preview /tmp/lv/portal
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P tools/lake_verity/blender_preview.py -- \
    --tex tools/lake_verity/assets/textures --tex "$P/stock/textures" --tex "$P/texset61" --tex /tmp/lv/portal/tex \
    --out "$P/portal_stock" --views top,game --region 18,16,46,40 --px 24 --target 32,29 --target_h 4 \
    /tmp/lv/art/chunk_5{37,38,40,41}.mesh.json "$P"/stock/chunk_5{37,38,40,41}_props.mesh.json \
    /tmp/lv/portal/portal_581.mesh.json
```

To preview the graybox, add `--lit`, because graybox materials are lit like stock ones.

Both builders read the stock chunks and stock set 61 from git (`assemble.STOCK_REV`, f0527f80e). They never read their own output, so re-running is safe and deterministic.

Both builders print a budget report and refuse `--write` if there is an error:

| check | limit | kind |
|---|---|---|
| model bytes per chunk | 0xF000, the land_data.c load buffer | error |
| BDHC bytes per chunk | 0x9000 | error |
| map polygons on screen (`assemble.camera_polys`) | 1800 of the DS's 2048 per frame; the rest is headroom for sprites, shadows and the stock props | error |
| map polygons in any 16 x 12 tile window, by face centroid | 1800 | warning (older, cruder check) |
| polygons per chunk | 1000; stock max is 977 | warning |
| texture set VRAM | 76416, the largest stock set (048) | warning |

How `camera_polys` works:

- It puts the real field camera behind the player on every walkable tile and counts the faces that survive the view frustum (near 150, far 900) and back-face culling. The DS keeps only those faces in polygon RAM, and a quad counts as one polygon.
- It checks two cameras:
  - CAMERA_TYPE_ZOOMED_IN: pitch 54.66 deg, distance 515.46, half-fov 10.46 deg.
  - The stair tilt from `field_camera_zones.c`: pitch 44 deg, distance 460, applied at full strength on every tile the zone touches (x 21..26, z 29..37).
- As a sanity check, the stock map scores 703 (zoomed in) and 687 (stair camera).

## 4. The graybox (commit fdb22f3bc)

The graybox is a test build of the castle made from stock set-61 textures. The user can test it from commit fdb22f3bc. The art replaced it in commit 488d1159d. To go back to the graybox, run `build_graybox.py`.

How `build_graybox.py` builds it:

- **Footprint:** every layout tile whose kind is not stock (forest, water, grass, ground, exit), plus the stock hut tiles (29..35 x 28..34).
- **Stock terrain:** stock faces whose centroid tile is in the footprint are dropped if they rise above the water or if they are lakebed lying entirely inside the footprint.
  - Lakebed that straddles the footprint edge is kept, hidden under the island, so no holes open.
  - Lakebed under the bridge is kept.
- **Tops:** one quad per tile at its layout height, merged into rectangles of at most 16 tiles.
  - The stair top is exactly the BDHC slope: h 4 at z 30.5, down to h 0 at z 37.5.
  - Tiles are split at z 30.5 and 37.5 so the drawn surface and the collision agree.
- **Sides:** each tile edge is visited once, and the higher side owns the vertical face.
  - Where the two heights cross (stair against rail), the side is made of triangles.
  - Faces towards water go down to h -4; faces towards ground go down to h 0.
  - Runs of side faces are merged, at most 16 tiles each.
- **Bridge:** a deck at h 0 with sides down to -0.25.
- **Doors:** each door niche's back wall gets a `dhole` overlay 0.05 tile in front of it.
- **Materials:** named `gb_<texture>`, lit like stock, with flat normals and one texture repeat per tile.
- **Props:** the stock `l_lake` water plane is kept.
- **Permissions and BDHC:** generated by `collision.py`.

Textures used by each surface:

| surface | texture |
|---|---|
| courtyard, landing, door floors | beach |
| terrace1 | ngrass |
| keep2 top | blueglayp |
| roof | blueglay |
| wall tops, rail | criff |
| walls | criffp |
| island sides | criffp2 |
| towers, gatehouse | hanger |
| stair | newstep |
| bridge deck | bridge |
| bridge sides | nbridge |
| launchpad | fenter |
| hatch | shadowchip |
| door niches | dhole |

Graybox budgets:

| chunk | polys | verts sent | model B | BDHC B (plates) | materials |
|---|---|---|---|---|---|
| 537 | 655 | 2215 | 30144 | 1046 (28) | 17 |
| 538 | 651 | 2216 | 30460 | 946 (26) | 19 |
| 540 | 838 | 2933 | 38704 | 904 (23) | 19 |
| 541 | 883 | 3102 | 41588 | 886 (23) | 25 |

- On screen: at most 542 polygons with the zoomed-in camera and 582 with the stair camera.
- Worst 16 x 12 window: 461 polygons.

Graybox renders, in `~/Documents/Lake Verity Update/pipeline_checks/`:

- `graybox_top.png`
- `graybox_game.png`
- `graybox_stair_game.png`
- `graybox_bridge_game.png`
- `graybox_vs_layout.png`, which shows the island lining up exactly with layout.py.

## 5. Assembling the art (`build_art.py`)

User direction: "Use the water and trees from the original textures. I don't want to change that stuff. Just the castle itself can be new." So the default, which is what is committed, is **stock-terrain mode**:

- **Stock terrain everywhere.** Each chunk starts from the stock chunk at f0527f80e, with the same geometry, materials and set-61 textures (round-trip exact). That covers water, trees, shores, tall grass, the SE path and the SW area.
  - `cut_stock` removes what rises above the water inside the footprint: the old island and the Verity Cavern hut, which is terrain.
  - It also removes the lakebed under the island's interior (footprint tiles whose 8 neighbours are all in the footprint).
  - Lakebed on the footprint's edge ring and under the bridge stays, so no holes open.
- **The only new terrain is the castle island.**
  - It is clipped out of the art chunk meshes: faces whose centroid lies in `layout.ISLAND` (with its octagon corners), grown by 0.7 tile (`in_island`).
  - That keeps the plateau, courtyard paving, cliff sides and the lv_foliage edge fringe, but not the art's lake shores.
  - Natural materials are dropped (`ISLAND_DROP`: lv_water, lv_foam, lv_canopy, lv_path).
  - lv_grass is redrawn with stock `tshadow`, using the stock material and stock UV scale of 1 repeat per 2 tiles (`GRASS_REMAP`), so the island grass matches the shore grass.
- **Skirts:** every vertical island or prop face whose bottom edge is under the water (h <= -0.9) gets a quad in the same material down to the lakebed at h -4 (`add_skirts`, 50 quads). No gap shows through the translucent l_lake water.
- **Props:** the stock `l_lake` water plane is kept in all four chunks. The castle and bridge are merged into the chunk models. Chunk 538 also gets the stock portal prop (`PORTAL_PROP`, see "The portal" below).
- **Textures:** only the textures the result uses are appended to set 61, and only their animations go into fldtanime. fldtanime is always rebuilt from the stock archive, so entries from older runs (lv_water) disappear.

`--art-terrain` gives the older mode (commit 488d1159d), where the art's chunk meshes replace the stock terrain completely.

Inputs are in `tools/lake_verity/assets/`, in the PLAN.md mesh format; see its README for counts.

- **`chunk_<id>.mesh.json`:** the art's terrain for that chunk. Only its island is used, unless `--art-terrain` is given.
- **Other `*.mesh.json` (castle, bridge):** positioned in absolute tiles.
  - They are split into chunks by face centroid and merged into the chunk models.
  - They are not map props. Map props would need build_model archive entries and an entry in the area's preload list.
- **`textures/<name>.png` + `<name>.json`:** each JSON holds `{"format", "repeat", "c0", "palette"?, "frames"?, "frame_ticks"?}`.
  - Textures are encoded with `nsbtx.encode_texture` and appended to stock set 61.
  - Stock textures stay, because area 62 is also used by Sendoff Spring, Lake Verity (low water) and both Lake Valor maps.
  - A name that clashes with a stock texture is an error.
  - The palette is `<texture>_pl` unless `"palette"` is given. Names are at most 16 characters.
- **Animations:** each texture with `"frames"` gets a fldtanime entry (frame index and `frame_ticks` VBlanks per frame) and a frame NSBTX named `<name>.1..N`. This follows the coronet_lava `add_lava_anim.py` precedent.
  - The field looks entries up by texture name in the current set, copies each frame's texels over the texture and never swaps the palette.
  - So the base texture and all its frames are re-indexed onto one shared palette (`share_palette`).
  - Frame textures do not go into the set.
  - At most 16 animated textures can be active on a map (`MAX_TEXTURE_KEYS`).
- **Lighting:** materials whose meshes carry `colors`, and that don't set `polygon_attr.lights`, are built unlit (lights 0, a colour per vertex, no normals), so the bake shows. Set `"lights": 1` for stock-like lit shading.
- **Water (`--art-terrain` only):** if any material uses `lv_water`, the stock `l_lake` prop is dropped (the props section is written empty, as in 283 stock chunks), so the two water planes don't z-fight. Use `--keep-lake` to keep it.
- **Height check:** every walkable tile's drawn floor must be within 0.25 tile of its layout/BDHC height.

Results of the committed assembly (stock-terrain mode, one-storey castle: no F2 block, F3 keep, roof deck,
hatch or north towers; the F1 roof terrace is fully open and the stock portal prop sits at its centre):

| chunk | polys | verts sent | model B | BDHC B | materials |
|---|---|---|---|---|---|
| 537 | 791 | 2628 | 35560 | 810 | 13 |
| 538 | 839 (+ the 5-quad portal prop) | 2794 | 37360 | 610 | 13 |
| 540 | 1034 (warning) | 3657 | 49112 (0xF000 = 61440) | 904 | 20 |
| 541 | 1176 (warning) | 4141 | 56724 | 886 | 26 |

- Set 61: 62 stock textures (unchanged) + 10 new ones: lv_chain, lv_cliff, lv_flame, lv_foliage, lv_glow, lv_paving, lv_roof, lv_stone, lv_trim, lv_wood. VRAM 54816 + 1648 = 56464 B. (lv_portal and lv_sigil went with the custom portal: was 59088 B.)
- Prop texture set (areabm_texset 71, Lake Verity only): stock texset 58 + the portal's g_demo_ana1..4, VRAM 15872 + 176 = 16048 B (stock 58: 3120 B; distorted Spear Pillar's texset 56: 18624 B). Map set + prop set = 72512 B, under the 76416 B of set 048 alone.
- fldtanime (stock + 1):

| member | texture | frames | VBlanks per frame |
|---|---|---|---|
| 55 | lv_flame | 4 | 4 |

- On screen: at most 779 polygons with the zoomed-in camera (at 32,32; 875 in the frustum before back-face culling) and 804 with the stair camera (at 25,33; 886 in the frustum). Worst 16 x 12 window: 569. The portal prop adds 5 quads (props are not counted by `camera_polys`). (The three-storey castle had 914/998 polygons in 537/538, 991/897 on screen and 689 in the worst window.)
- 0 walkable tiles are off the layout height. Permissions and BDHC are unchanged from layout.py.
- The gameplay tiles check out:
  - The only 0x6e door tile is DOOR_1F (32,33), walkable at h 0; the exit step (32,34) is walkable at h 0.
  - Every terrace tile (26..38 x 23..32) is at h 4. The portal footprint around the launchpad (32,27) (`layout.PORTAL_TILES`, 38 tiles) is blocked, as in stock Spear Pillar; the rest of the terrace is walkable. The old north tower tiles (25,22)/(39,22) are parapet wall (blocked); the south towers (25,33)/(39,33) are blocked at h 10.
- Renders in `pipeline_checks/`: `portal_stock_top.png` and `portal_stock_game.png` (the terrace with the stock portal); `exterior_v2_top.png`, `exterior_v2_game.png` and `exterior_v2_vs_layout.png` (one-storey castle, still with the old custom portal). The older `art_stockterrain_top.png`, `art_stockterrain_game.png` and `art_stockterrain_bridge_game.png` show the three-storey castle.
  - Trees, water, shores and grass are identical to `stock_top.png` / `stock_game.png`.
  - There are no seams where the island meets the water.
- The full-art mode (488d1159d) had 719/781/1141/978 polygons, set 61 at 73088 B VRAM and 827/713 on screen. Its renders are `art_final_*.png`.

### The portal

The terrace portal is the stock Distortion World portal of distorted Spear Pillar, not new art (user direction: reuse
what is in the game, no new textures).

- **Asset.** Build model 581 `d5_ana_pl` (14788 B): 5 nodes, 5 lit materials, 5 horizontal quads, posScale 8.
  - Node 0 (the 1.6-tile core, `g_demo_ana3`) is at (0, 8, 14) world units from the prop origin. Nodes 1-4 are drawn with node 0's matrix restored, so their translations add to it: the two 7.8-tile dark rings (`lambert14` and `g_demo_kage1_lm6`, texture `g_demo_ana4`) at y +2 / +4, `g_demo_ana2` (5.5 tiles, static scale 0.9) at y +6 and `g_demo_ana1` (3.1 tiles) at y +10.
  - Textures: `g_demo_ana1/2/4` a3i5 64x64, `g_demo_ana3` pltt16 32x32, from areabm_texset 56.
  - Animation: `bm_anime_list[581]` = bm_anime 80, BCA0, 240 frames, looping; it spins nodes 1-4 about y. It starts when the prop loads.
  - Stock placement: map_data_379 at chunk-centred (248, 56, 150) = the centre of tile (31,25) minus 2 units in z, 8 units above the floor (y 48). Stock permissions block 5/7/7/7/7/5 tiles in rows dz -3..+2 around that tile.
- **Placement here.** `build_art.PORTAL_PROP` in chunk 538, after the l_lake record: (-248, 88, 182) = the same offsets around LAUNCHPAD (32,27) on the terrace (world y 80). Scale 1, no rotation (props ignore rotation anyway). The visible vortex covers about x 30..35, z 25..30.5; the quads span x 28.6..36.4, z 23.6..31.4, at h 4.6..5.1.
- **Collision.** `layout.PORTAL_TILES` copies the stock footprint (38 tiles, blocked at h 4); BDHC is unchanged. The 18 edge tiles carry the launchpad bg events (gameplay.md).
- **Area.** Area 62 is shared, so `stock_portal.py` gives Lake Verity its own area 0x4D = (props list 71, set 61, light 0):
  - `area_build` 71 = [311, 72, 74, 581];
  - `areabm_texset` 71 = stock texset 58 + `g_demo_ana1..4` and their palettes, byte-identical to texset 56. The palettes are appended contiguously in stock order (16/64/32/16 B), because `g_demo_ana1` and `g_demo_ana4` are a3i5 with 16-byte palettes; their texels use only indices 0..5 and 0..1, so they never read past them anyway.
  - `MAP_HEADER_LAKE_VERITY.areaDataArchiveID` = 0x4D. Matrix 102 is used by no other header.
  - Re-running rewrites the same entries; `build_interior.py` rewrites only 0x4C.
- **Why not the shared list 58:** Sendoff Spring, Lake Verity Low Water and both Lake Valor maps would each load the 15 KB model, its animation and 12.8 KB more prop texture VRAM for a prop none of them places.

### The launchpad ring

A low stone ring inlaid in the terrace around the portal, modelled in [Forma](https://github.com/wrong-nebula/forma)
(a headless CAD modeller with a pipe language) and merged into the chunks like the castle.

- **Model:** `tools/lake_verity/forma/portal_ring.forma`, in tiles (Z up, +Y north, origin at the portal prop's
  centre on the terrace floor):
  - `band`: a stone annulus, radius 3.55 to 4.15, 1/16 tile tall (`pipe`, 32 segments);
  - `glow`: a 0.2-tile groove strip on top of the band;
  - `pearls`: 8 hexagonal studs (radial array, r 3.85).
- **Conversion:** `portal_ring.py` exports the model as OBJ through the pinned Forma release, then:
  - places it at the portal prop's centre (32.5, 27.375), h 4;
  - drops undersides and north-facing walls (and all of the glow but its top);
  - fans the hexagon caps into quads;
  - gives tops planar UVs at the paving's 16 texels per tile, walls UVs along the arc, and the glow the centre
    line of lv_glow's blob across the groove;
  - bakes vertex colours from the nearest terrace paving vertex of `castle.mesh.json`, shaded by sun angle (SW,
    above) and tinted per part, snapped to 5-5-5.
- **Materials:** `lv_stone` (band), `lv_pearl` (lv_stone, pink tint), `lv_ring_glow` (lv_glow, a3i5, violet,
  `cull none`, polygon ID 4, distinct from the castle's glow 1, flame 2 and foam 3). No new textures, so set 61
  and fldtanime are unchanged.
- **Size:** 142 polygons (68 band, 32 glow, 42 pearls), split by face centroid: chunk 537 791 -> 850,
  chunk 538 839 -> 922 (soft cap 1000). The zoomed-in camera's worst frame goes from 779 to 910 polygons (of 1800).
- **Gameplay:** visual only. The ring's outer edge is just outside the portal footprint (`PORTAL_TILES`, x 29..35),
  under the tiles the player stands on to use the portal. It is 1/16 tile tall, so the BDHC and permissions stay
  as they were, and it stays when `FLAG_LAKE_VERITY_PORTAL_HIDDEN` hides the portal (the spot of the Arc 3 Palkia
  scene).
- **Why Forma:** the ring is hard-surface geometry (annuli, radial arrays), which a Forma script describes in three
  lines, and its watertight output with semantic face tags (top, side, bore, bottom) makes the face culling simple.

## 6. A new texture set and area data entry

Lake Verity already has its own area data entry, 0x4D (section 5, "The portal"), but it still uses the shared set 61. Appending to set 61 works without touching anything else, and set 61 is still below the largest stock set. A separate texture set is only needed if either of these happens:

- the other four area-62 maps must not pay the extra VRAM of the art textures;
- Lake Verity needs its own area light (then only entry 0x4D changes).

`build_art.py --write --new-set` does it, following the Mt. Coronet lava precedent (`tools/coronet_lava/make_texset.py`, `add_area_data.py`, `docs/coronet_1f_lava/PLAN.md`). Set 075 and area 0x4C belong to the castle interior.

1. **Texture set.**
   - It writes `res/field/maps/texture_sets/map_texture_set_076.nsbtx`, which is stock set 61 plus the art textures.
   - It appends that file to both `texture_sets/meson.build` (after `map_texture_set_075.nsbtx`) and `map_texture_set.order`. The NARC index is the list position.
   - It restores set 61 to stock.
2. **Area data.** It sets the texture set of entry 0x4D (written by `stock_portal.py`, which must run first) to 76. Each entry is `u16 props list, u16 texture set, u16 dummy, u16 area light`. Re-running rewrites the same set and entry. `stock_portal.py --write` puts it back to 61.
3. **Map header.** Nothing to do: `MAP_HEADER_LAKE_VERITY` already uses 0x4D.
4. **Optional light.** `tools/coronet_lava/add_area_light.py` shows how to add an area light; put its id in entry 0x4D.

fldtanime is keyed by texture name, not by set, so the animations work with either set.

## 7. Round-trip results (`roundtrip.py --generated`: all pass)

| check | result |
|---|---|
| NSBMD parse -> build, stock 537/538/540/541 | byte-identical |
| GX display lists decode -> encode | byte-identical, 52/52 shapes |
| mesh.json -> NSBMD -> decode | same faces (positions, UVs, normals) and material attributes |
| NSBTX rebuild, all 75 map texture sets | 74 identical; set 007 differs (the coronet tools renumbered its dictionaries) |
| set 61 textures decode -> encode -> decode | 72/72 same pixels (62 stock + 10 art) |
| map_data unpack -> pack | 667/667 identical |
| BDHC read -> write | 667/667 identical |
| BDHC strip builder vs stock | 666/667; map_data_184 has a zero-depth plate that the stock tool listed once more |
| collision.bdhc vs layout, 4 chunks x 1024 tile centres | 0 mismatches |
| checked-in chunks: BDHC and permissions vs layout | 0 mismatches, identical |

In the mesh.json round trip, our strips send 3 to 4% more vertices than Nintendo's (chunk 541: 3394 vs 3314 vertices, 44548 vs 43704 B).

## 8. Known gaps and open problems

- **Post-pret paths (2026-12):** pret moved `res/field/maps/{data,texture_sets}` to `res/field/mapmodels/` and
  the map matrices into `res/field/maps/groups.json`, and replaced the area NARCs (`area_data.narc`,
  `area_build.narc`, `areabm_texset.narc`, `build_model.narc`) with `res/field/area_data/*.json` and
  `res/field/props/`. `assemble.py`, `build_art.py` (except `--new-set`), `layout.py`, `roundtrip.py` and
  `collision.py` use the new paths, and `build_art.py --write` reproduces the checked-in files byte for byte.
  `stock_portal.py`, `build_interior.py`, `dump_stock.py` (its props) and `build_art.py --new-set` still read or
  write the old NARCs and fail until they are ported.

- **Lighting vs PLAN.md:**
  - The art's coloured materials are unlit (baked), so they won't follow the area light or darken at night. Stock map materials are lit.
  - Needs an art-direction decision, ideally checked on hardware at night. The alternative is `"lights": 1` per material.
- **Area 62 is shared:** set 61 grew from 44320 to 56464 B of VRAM, and Sendoff Spring and Lake Valor load it too. That is well within stock precedent (76416). Section 6 is the way out if needed. (Lake Verity's own props list and prop textures are already separate: area 0x4D.)
- **Chunk density:** chunks 540 (1034) and 541 (1176) are over the 1000-polygon soft warning, because the stock trees and shores stay and the island is added on top. All models are at least 4.7 KB under the 0xF000 buffer.
- **Mixed lighting:** the stock terrain and the tshadow island grass are lit; the castle, cliffs, paving and fringe are unlit with baked colours. They may drift apart at night or under a different area light.
- **Island edge:** the art's lv_foliage fringe and lv_cliff sides are kept as part of the island. They were painted for the art's own grass, next to stock tshadow; this reads fine in the renders.
- **Per-frame count:**
  - `camera_polys` models the camera without its 6-frame follow delay and ignores sprites, shadows and stock props (hence the 1800 limit).
  - It assumes the materials' cull flags are what the DS uses.
  - The real count needs the ROM.
- **Not verified in-game:**
  - the fldtanime frame format (it matches the coronet_lava precedent);
  - the tex4x4 encoder, which is simple (extreme colours per 4x4 block);
  - fog and area light colours.
- **Strip efficiency:** 3 to 4% more vertices than stock. Harmless.
- **Stock portal prop, not verified in game:** that area 0x4D loads (model 581's texture binding to areabm_texset 71 is GF_ASSERTed), that the vortex sits at the right height and spins, and how it looks under Lake Verity's outdoor light (its materials are lit). The renders show a static, unlit pose.
- **Not handled here:**
  - map props with their own build_model archive entries (the portal reuses stock model 581);
  - the 539/542 filler chunks (unchanged);
  - LAKE_VERITY_LOW_WATER's own chunks: the gameplay branch now uses matrix 102 for every story state.
- **layout.py:** water was at h 0. It is now `WATER_H = -0.5`, matching the stock BDHC on 3730/3730 non-island tiles. This was a genuine bug, fixed in f6bb633bf; the docstring is correct.
