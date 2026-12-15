# Route 218 — Everspring Sanctuary Redesign Contract

## Pro Redesign Revision (Arc 1 East → West On-Foot Flow)

Branch: `feat/route218-pro-redesign`
Target: **Native macOS / iOS / Linux SDL3 port ONLY** (DS `.nds` ROM is deprecated).

This revision applies multi-tier NDS mapcraft (odd-width symmetry, 3-wide roads/bridges/stairs, open southern sightlines, asymmetric elevations & waterfalls, and raised outer edge skirts) tailored for Route 218's **Arc 1 East → West** (Jubilife → Canalave) progression:

- **4 Walkable Elevation Tiers + Sculpted Backdrop:**
  - `h = 0.0` (`y = 0`): **East Arrival Glade** (`x=109..120, z=755..760`), **West Blossom Glade** (`x=71..81, z=749..756`), and **SW Spiral Blossom Meadow** (`x=73..84, z=756..763`).
  - `h = 1.0` (`y = 2`): **Raised Central Gardevoir Sanctuary Island** (`x=87..101, z=745..759`, 15×15 odd-centered octagon at `(94, 752)`).
  - `h = 1.5` (crest): **West Arched Moonbridge** (`x=82..86, z=751..753`, 3-wide, chunk 050, `0.0 → 1.5 → 1.5 → 1.0`).
  - `h = 2.0` (`y = 3`): **East Overlook Terrace** (`x=107..119, z=745..753`, replacing the removed flat pier) and **NW Fairy-Ring Terrace** (`x=73..79, z=744..748`).
  - `h = 2.5` (crest): **Sweeping East Moonbridge** (`x=102..106, z=751..753`, 3-wide, chunk 051, `1.0 → 2.5 → 2.5 → 2.0`).
  - **Non-walkable Scenic Depth:** Staggered 3-tier north backdrop cliffs (`z=736..742, x=81..107`, `h = 2.0 / 4.0 / 6.0`) with **two asymmetric waterfall clefts** (`(92, 736, 95, 741)` behind the Gardevoir Fountain and `(103, 736, 104, 740)` framing the East Overlook), **3 mossy South Lagoon rocky islets** (`z=764..765`, `h = 0.5..1.5`), and **stepped outer edge skirts** (`h = 1.5..4.0` behind the gatehouses & northern woodland while keeping both gatehouse footprints at `h = 0.0`).
- **Odd-Centered Symmetry & Road Discipline:**
  - All main cobble roads, both staircases (`NW: x=75..77, z=749..751`; `East: x=115..117, z=752..754`), and both arched Moonbridges (`z=751..753`) are **3 tiles wide**.
  - A **1-wide stepping-stone spur** (`x=76, z=746..748`) is reserved exclusively for the sacred NW Fairy-Ring secret (`LOCALID_EVERSPRING_ITEM_WEST`).
  - The **Gardevoir Fountain** (`x=93..95, z=750..752`, 3×3 blocked) is odd-width, centered on `x=94`, and sits **100% inside chunk 050** (`x <= 95`).
- **Open Southern Foreground Sightlines:**
  - Zero tall trees (`tree`) appear within 2 tiles south of any walkable road, meadow, plaza, bridge, or staircase tile. Low coastal boulders (`rock`), glowing mushrooms (`mushroom`), and shoreline lagoon water/islets frame southern edges cleanly.
- **BDHC Ramps (`tools/everspring/collision.py`):**
  - Every ramp stays strictly inside its 32×32 chunk and meets flat landings at exact tile centres with `0` height drift at every tile centre and quarter-step:
    - NW Staircase (chunk 050): `x=75..78, z=748.5..752.5`, `h: 2.0 → 0.0` (`-0.5/tile`)
    - East Grand Staircase (chunk 051): `x=115..118, z=751.5..755.5`, `h: 2.0 → 0.0` (`-0.5/tile`)
    - West Moonbridge (chunk 050): `x=81.5..84.5` (`+0.5/tile`, `0.0→1.5`), `84.5..85.5` (flat `1.5`), `85.5..86.5` (`-0.5/tile`, `1.5→1.0`), `86.5..87.0` (flat `1.0`)
    - East Moonbridge (chunk 051): `x=101.5..104.5` (`+0.5/tile`, `1.0→2.5`), `104.5..105.5` (flat `2.5`), `105.5..106.5` (`-0.5/tile`, `2.5→2.0`), `106.5..107.0` (flat `2.0`)

Run from the repository root with Python 3, NumPy and Pillow:

```sh
python3 tools/everspring/layout.py --ascii --check
python3 tools/everspring/collision.py
python3 tools/everspring/build_art.py --write
python3 tools/everspring/build_art.py --check-files --preview /tmp/route218
```

After rebuilding on macOS, run the full East → West viewpoints, dialogues, bridges, staircases, and gate warp tour:

```sh
python3 tools/everspring/verify_route218.py build_macos /tmp/route218-live --night --fx --wide
```

## 1. Design Vision & Art Direction

Redesign Route 218 (**Everspring Sanctuary**, between Canalave City and Jubilife City, `MAP_050` + `MAP_051` on `map_matrix_000` row 23 cols 2–3, world coords `x=64..127, z=736..767`) into a multi-tiered **Crescent Fairy Glade** anchored by a monumental **Gardevoir Fountain**.

- **Math-driven assets, authentic Platinum art direction:**
  - Procedural Python generators (`tools/everspring/`) produce all new 3D geometry (`NSBMD` meshes in `map_data_050.bin` / `map_data_051.bin`) and pixel-art textures (`map_texture_set_077.nsbtx`) from equations (SDF shapes, logarithmic spiral blossoms, Voronoi/rounded-box moonstone cobbles, trigonometric caustic water, lathed/extruded low-poly Gardevoir statue & fountain tiers, glowing mushrooms, Rift Crystal obelisk) — **strictly snapped to Platinum's 16px/tile texel grid, 16-color BGR555 palettes with controlled Bayer dithering, crisp dark outlines, and baked vertex-color lighting/AO**.
  - Native **SDL3 runtime math FX** (`kind = 6`, Everspring Fairy Sanctuary in `src/fx_weather.c` + `subprojects/libntr`) adds gentle drifting bioluminescent spores/petals, subtle twilight lavender-indigo color grading, soft water reflections/caustics, and screen-blended glow without clipping to harsh white.
- **Keep stock Canalave/Jubilife seam safety:** `map_texture_set_077.nsbtx` starts from a copy of stock `map_texture_set_015.nsbtx` (preserving stock texture names if edge chunks ever load) and appends/overrides Everspring fairy textures.

## 2. Shared Registry (Registered on Base Commit — Do Not Re-register)

| Asset | ID | Notes |
|---|---|---|
| Area Data | `area_data_079` | `prop_model_set_011`, `map_texture_set_077`, `lighting_set_005` |
| Texture Set | `map_texture_set_077` | Base `map_texture_set_015` + Everspring math-generated fairy textures |
| Lighting Set | `lighting_set_005` | Custom twilight-fairy lighting curves |
| Route 218 Header | `res/field/maps/route_218/header.json` | `"areaData": "area_data_079"` |
| SDL3 Weather FX Kind | `kind = 6` (`SIM_Weather_Set(6, ...)`) | Everspring Fairy Sanctuary shader mode |

## 3. Redesigned Layout Contract (World Coordinates: `x=64..127`, `z=736..767`)

Chunk boundary: `MAP_050` covers `x=64..95`, `MAP_051` covers `x=96..127`. Both span `z=736..767`.

### Fixed Gate Warps (NEVER MOVE)
| Warp | World `(x, z)` | Gate Pad (`h=0.0`) | Notes |
|---|---|---|---|
| Canalave Gate (West) | `(70, 754)`, `(70, 755)` (`0x006D`) | `x=64..70, z=752..758` | Exits east into West Blossom Glade |
| Jubilife Gate (East) | `(121, 758)`, `(121, 759)` (`0x006C`) | `x=121..127, z=756..762` | Exits west into East Arrival Glade |

### Major Zones (Arc 1 East → West Order)
1. **East Arrival Glade (`x=109..120, z=755..760`, `h = 0.0`)**: 3-wide curving moonstone cobble road emerging from Jubilife Gate past the East Sanctuary Sign `(119, 756)` north-west to the East Grand Staircase landing `(115..117, 755)`. Includes an **organic crescent tall-grass pocket** (`25` tiles, 5 internal flower clearings) tucked south-west of the road, an open low-rock southern shoreline, and the **East Lower Surf Cove Landing** (`x=109..110, z=757..758`, `h = 0.0`) meeting the South Lagoon cleanly.
2. **East Grand Staircase (`x=115..117, z=752..754`, 3-wide, chunk 051)**: Climbs smoothly from `h = 0.0` (`z=755`) up to `h = 2.0` (`z=751`).
3. **East Overlook Terrace (`x=107..119, z=745..753`, `h = 2.0`)**: Elevated bluff replacing the old flat pier, overlooking the moonlit lagoon and Gardevoir Sanctuary below. Carries a 3-wide cobble promenade straight west to the Sweeping East Moonbridge, `LOCALID_EVERSPRING_CLEFAIRY_EAST` at `(109, 747)` (`y = 3`), and `LOCALID_EVERSPRING_ITEM_EAST` (Super Potion) at `(114, 746)` (`y = 3`). Wisteria trees frame ONLY the north/east rear (`z <= 744`, `x >= 120`).
4. **Sweeping East Moonbridge (`x=102..106, z=751..753`, 3-wide, chunk 051)**: Elevated arched bridge connecting East Overlook Terrace (`x=107, h=2.0`) to Central Island (`x=101, h=1.0`), cresting at `h = 2.5` (`x=104..105`), guarded on `z=750` and `z=754` by `water_block`.
5. **Raised Central Gardevoir Sanctuary Island (`x=87..101, z=745..759`, 15×15 odd-centered octagon at `h = 1.0`)**: Center axis `(94, 752)` aligned with both 3-wide bridges.
   - **Gardevoir Fountain (`x=93..95, z=750..752`, 3×3 blocked, 100% in chunk 050)**: Standing tiles `(93..95, 753)` walkable at `h = 1.0`; facing NORTH triggers `Route218_GardevoirFountain` (`BG_EVENT_TYPE_FACING` at `(93..95, 752)`, `y = 2`).
   - **Rift Conduit Crystal Pillar (`x=97..98, z=747`, 2×1 blocked, chunk 051)**: Standing tiles `(97..98, 748)` walkable at `h = 1.0`; facing NORTH triggers `Route218_RiftShrine` (`BG_EVENT_TYPE_FACING` at `(97..98, 747)`, `y = 2`).
   - **Open Rose-Window Sightlines**: Blossom accents only at far north `(90, 745)` and `(98, 745)`, mushrooms at `(92, 745), (94, 745), (96, 745)`, and spirit lanterns at diagonal corners `(88, 747), (100, 747), (88, 757), (100, 757)`.
6. **West Arched Moonbridge (`x=82..86, z=751..753`, 3-wide, chunk 050)**: Arched bridge connecting Central Island (`x=87, h=1.0`) down to West Blossom Glade (`x=81, h=0.0`), cresting at `h = 1.5` (`x=84..85`), guarded on `z=750` and `z=754` by `water_block`.
7. **West Blossom Glade (`x=71..81, z=749..756`, `h = 0.0`)**: 3-wide curving moonstone cobble road meeting Canalave Gate `(70, 754..755)`, `LOCALID_EVERSPRING_SIGN_WEST` at `(73, 752)` (`y = 0`), and a north-shore Surf cove at `(81, 749)` connecting into the continuous North Lagoon waterfall channel (`z=743`).
8. **NW Fairy-Ring Terrace (`x=73..79, z=744..748`, `h = 2.0`) & NW Staircase (`x=75..77, z=749..751`, 3-wide, chunk 050)**: Elevated fairy-ring clearing framed by mushroom clusters and a **1-wide secret stepping-stone spur** (`x=76, z=746..748`) leading to `LOCALID_EVERSPRING_ITEM_WEST` (Great Ball) at `(76, 745)` (`y = 3`).
9. **SW Spiral Blossom Meadow (`x=73..84, z=756..763`, `h = 0.0`)**: Scalloped crescent tall-grass meadow (`68` tiles) centered on `SPIRAL_MEADOW_CENTER = (79.0, 760.0)` (`sin(3θ - 1.55r)`) with wildflower clearings around `LOCALID_EVERSPRING_CLEFAIRY_WEST` at `(79, 760)` (`y = 0`) and low coastal rock framing (zero foreground trees).
10. **North Staggered Cliffs (`x=81..107, z=736..742`) & South Lagoon Islets (`z=764..765`)**: 3-tier sculpted backdrop (`h = 2.0 / 4.0 / 6.0`) with asymmetric waterfalls (`(92, 736, 95, 741)` and `(103, 736, 104, 740)`), plus 3 mossy rock islets in the southern bay preserving full Surf connectivity across both North and South lagoon pockets.

### Exact Event & NPC Anchor Coordinates (Single Source of Truth)
| Entity | Kind | World `(x, z)` | `h` | `y` | Facing / Trigger |
|---|---|---|---|---|---|
| `Route218_GardevoirFountain` | `BG_EVENT_TYPE_FACING` | `(93, 752)`, `(94, 752)`, `(95, 752)` | `1.0` | `2` | `BG_EVENT_DIR_NORTH` (stand at `z=753`) |
| `Route218_RiftShrine` | `BG_EVENT_TYPE_FACING` | `(97, 747)`, `(98, 747)` | `1.0` | `2` | `BG_EVENT_DIR_NORTH` (stand at `z=748`) |
| `LOCALID_EVERSPRING_RIVAL` (Garius) | Object (`OBJ_EVENT_GFX_GARIUS`) | `(97, 749)` | `1.0` | `2` | `DIR_NORTH` (studying Rift Conduit), `FLAG_HIDE_EVERSPRING_RIVAL` |
| `Route218_RivalScene` | Coord Events (x2) | East `x=100, z=751..753` & West `x=88, z=751..753` | `1.0` | `2` | `VAR_EVERSPRING_RIVAL_SCENE_STATE == 0` |
| `LOCALID_RIFT_RESEARCHER` | Object (`OBJ_EVENT_GFX_SCIENTIST_F`) | `(89, 748)` | `1.0` | `2` | `DIR_SOUTH` |
| `LOCALID_EVERSPRING_CLEFAIRY_WEST` | Object (`OBJ_EVENT_GFX_CLEFAIRY`) | `(79, 760)` | `0.0` | `0` | `DIR_NORTH` |
| `LOCALID_EVERSPRING_CLEFAIRY_EAST` | Object (`OBJ_EVENT_GFX_CLEFAIRY`) | `(109, 747)` | `2.0` | `3` | `DIR_WEST` |
| `LOCALID_EVERSPRING_ITEM_WEST` | Object (`OBJ_EVENT_GFX_POKEBALL`) | `(76, 745)` | `2.0` | `3` | `VisibleItems_Route208_GreatBall` |
| `LOCALID_EVERSPRING_ITEM_EAST` | Object (`OBJ_EVENT_GFX_POKEBALL`) | `(114, 746)` | `2.0` | `3` | `VisibleItems_EternaCity_SuperPotion` |
| `LOCALID_EVERSPRING_SIGN_WEST` | Object (`OBJ_EVENT_GFX_SIGNBOARD`) | `(73, 752)` | `0.0` | `0` | `Route218_SanctuarySign` |
| `LOCALID_EVERSPRING_SIGN_EAST` | Object (`OBJ_EVENT_GFX_SIGNBOARD`) | `(119, 756)` | `0.0` | `0` | `Route218_SanctuarySign` |

## 4. Gardevoir Fountain Lore Contract

- **Who she was:** Long before the Canalave–Jubilife gatehouses were built, a tear in space opened over this coastal marsh, threatening to swallow travelers and drown the shore. A lone **Gardevoir** stood at the heart of the marsh and poured out her aura—not to shatter the rift, but to weave its wild energy into a living ward. Where her power settled, the marsh bloomed into an eternal spring of luminous flowers whose spiral pattern still echoes the barrier she wove.
- **The Fountain:** Travelers from Canalave and Jubilife raised this moonstone fountain in her likeness—arms outstretched, keeping the waters clear and calm. Legend says whenever the rift beneath Everspring stirs again, the fountain's waters brighten and the meadow's spiral blossoms answer her call.
- **Integration with existing story:** Keep Barry's existing rival dialogue (Cyrus, Totems, father's conduits), the Rift Researcher's spiral-flower observation, both Clefairies, and the Rift Crystal's warm vibration.
