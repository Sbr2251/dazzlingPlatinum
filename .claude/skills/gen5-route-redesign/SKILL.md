---
name: gen5-route-redesign
description: Step-by-step playbook for redesigning a Dazzling Platinum route, forest, or landmark to match a Pokémon Iridium or Pokémon Black 2 / White 2 reference screenshot, including real Gen 5 asset mining, 3D geometry & shader guardrails, fast Metal builds, and an independent visual critic QA loop until all 6 categories score >= 9/10.
---

# Gen 5 / Pokémon Iridium Route Redesign Playbook

Use this skill whenever porting a reference screenshot from **Pokémon Iridium** or **Pokémon Black 2 / White 2** into a Dazzling Platinum overworld route, forest, bluff, or dungeon.

---

## Phase 0 — Reference Dissection & Gen 5 Asset Mining (Before Any Code)

1. **Crop & zoom the reference first.**
   - Save a clean cropped reference image (`/tmp/<biome>_ref_crop.png`) and generate a 4× zoomed tile contact sheet isolating: cliffs & footings, ground turf & tall grass, water/waterfalls/shorelines, hero landmarks, and small props (boulders, mushrooms, tufts, logs, bridges).
   - Sample exact target hex ramps directly from the reference — never eyeball palettes from memory.

2. **Mine real Game Freak Gen 5 pixel art BEFORE writing procedural noise.**
   - Check `tools/texpack/demo/TexturePack/by_name/` first and build a quick Pillow contact sheet for candidate textures. Quantizing real hand-pixeled Gen 5 art into your target biome's 16-color palette (`_load_quantized()`) beats procedural noise every time on crispness and texel density:
     - **Two-layer tall grass:** `c1_kusa_ec2.png` (base rosette) + `c1_kusa_ec1.png` (lifted sunlit blade tips). Keep `index 0` set to a rich meadow-shadow green (just slightly deeper than `ef_sod`) so outer patch borders stay organically scalloped while interior tiles knit together without checkerboard gutters. Never overwrite perimeter `0` pixels into solid opaque squares.
     - **Tree canopies:** `g5_54ki02bx.png` (lower/mid scalloped leaf tiers) + `g5_54ki02dx.png` (crown top) quantized at native `64×64` to the biome's woodland palette. Avoid blurry procedural blobs or bleached pale yellow-green crown spotlights.
     - **Waterfall splash foam:** `c2_taki_shibu_1.png` — **always zero the top 3 rows (`[:3, :] = 0`)** to eliminate its stray single-pixel floating white dot above the foam crest.
     - **Cliffs, boulders, water & bridges:** Inspect `*gake*`, `*iwa*`, `*Rock*`, `*taki_sakai*`, `*kawa*` before writing procedural rock. Always check lighting direction on extracted assets (top-lit crown → dark grounded base; e.g., raw `c2_Rock3_2.png` has inverted dark-top/light-bottom luminance and must not be mapped directly).

---

## Phase 1 — Layout, Elevation & 3D Geometry Rules

### 1. Hero Vista Composition
- Stage the reference's signature landmark combination (e.g., waterfall + plunge pool + floating river prop + boulder/mushrooms + tall-grass ribbon + hero landmark) inside **one single 16:9 hero camera frame** rather than pushing landmarks apart with a staircase or empty corridor in between.
- Preserve all immutable gameplay entities in `res/field/maps/<map>/events.json` (Cut trees, Poké Ball pickups, trainers, story NPCs/tablets, warp/coord events) and verify every entity's `y` matches its terrace height (`y == h + 1 if h else 0` when required by `validate_layout`).

### 2. Terraces, Cliffs & Recessed Staircases
- **Flush cliff/stair alignment:** Align terrace drop lines flush with stair heads so stairs never cut an excavated "cellar pit" into flat upper turf or project raw side walls onto flat lower turf.
- **Chunk boundaries:** Keep multi-tile stair inclines strictly inside their 32×32 map chunk (`top + 2 * steps <= 64` for `0.5/tile` ramps).
- **Avoid DS affine UV shear on stairs:** Never map striped wood (`ef_bark`) onto foreshortened stair side walls or non-rectangular trapezoids — Nitro/DS affine UV interpolation turns trapezoids into diagonal crosshatch/waffle moiré. Use solid cliff rock cheeks (`ef_cliff`) on stair side flanks (`dx != 0`) and `ef_bark` only on front-facing step risers (`dz != 0`). Do not add raised curb boxes or dark threshold bars that poke above the upper grass lip.
- **No overhanging props:** Never let a multi-tile prop (such as a 4-tile hollow log) start near a cliff edge and overhang the drop at the upper terrace elevation (it renders as an orphaned cliff pillar).

### 3. Watertight Riverbanks & 45° Corners
- **Watertight bank seam:** Emit the vertical bank wall at exact tile edge down to `low - 0.10`, and place the top earth bevel strictly inside `[a, b]` above `ef_sod` (`high + 0.015..0.012`) with zero `±tx` corner extension barbs.
- **Zero dark corner miter seams:** Map riverbank top lips and diagonal corners strictly to pure warm rock/earth UVs (e.g., `v = 0.28..0.46`) — **never** include a cliff texture's dark grass-brow shadow row (`v ≈ 0.14`) on riverbank rims.
- **Safe 45° inside-corner chamfers:** Keep 45° diagonal bevels strictly `< 0.50` (`0.42–0.46`). Values `≥ 0.50` overlap adjacent corners (`0.54 + 0.54 > 1.0`) and z-fight into a crisscross lattice.
- **Zero crenellated shoreline teeth:** Never inset `ef_bank` shoreline water-shadow quads per tile (`a + tx .. b - tx`); emit full tile edge `a..b` with a smooth periodic wave so straight shorelines render as one continuous dark-blue depth contour.
- **Smooth outer bends:** Avoid 1-tile river pits, stray 1-tile grass teeth behind bridge railings, or rapid 3-step 1-tile zigzags; favor gentler 2-tile runs along diagonal outer banks.

### 4. Waterfalls, Plunge Pools & Bridges
- **Flush cliff-matched waterfall cheeks:** Start the falling `ef_falls` curve right near the true cliff brink (`z - 0.28`, never `z - 0.96`!) so no flat horizontal cut line slices the upstream pool. Frame both sides with flush cliff-matched dark-rock cheeks (`<= cliff_top - 0.02`, stone-only UVs `v = 0.24..0.98`, never protruding knobs or green grass tabs) extending forward to `z + 1.32` to seal dark-blue corner water pockets behind the splash foam.
- **Silky vertical curtains & crisp plunge pools:** Keep `ef_falls` strongly vertical (avoid strong `sin(y)` horizontal wave banding!) with sparkling white vertical side curtains extending all the way to `y = 0` to prevent upper-corner teal gaps. Render `ef_eddy` plunge pools as crisp 2-band pixel-stepped concentric aqua ripple arcs (~75% waterfall width so they clear side banks). **Never** use checkerboard `outer_dither` on horizontal water quads — at 48° camera pitch it aliases into dark vertical comb teeth.
- **Bridges:** Subdivide bridge decks per tile (zero affine UV shear), use dark-water `ef_bank` (never green `ef_root`) for bridge water drop shadows, add solid timber end-sill abutments at both bank landings, and emit submerged pilings + white `ef_ripple` foam rings consistently around **every** pier that stands in water.

### 5. Sculptural Landmarks, Props & Clearance Buffers
- **Multi-tier stacked landmarks (e.g., giant stumps):**
  - Spread horizontal XY offsets so every lower tier's outer corners stay strictly inside the upper tier's footprint (zero protruding "crescent horns" or triangular beaks) while leaving each tier's top center clearly visible.
  - Double-check 2D polygon winding whenever writing custom clipped cast-shadow geometry (`_clip_poly_convex`): ensure clip vertices are true CCW so `dp >= 0` actually emits triangles, and verify Y-up triangle winding (`(sc, p1, p0)`) so GPU back-face culling does not drop them. Keep inter-tier AO warm and subtle (1 shade darker, never pitch-black).
- **Anti-cloning prop variation:** Vary boulder clusters (1-rock crag, 2-rock asymmetric, 3-rock mirrored), mushroom stem counts (3–5 stems) and warm taupe tones, and ground grass-tuft sizes/horizontal UV flips.
- **Mandatory clearance exclusions:** Enforce explicit tile-buffer checks around landmarks before placing trees, tall grass, or decals:
  - `near_stair`, `near_stump`, `near_rock`, `near_bridge`, `near_river`, `near_log`, and `under_north_cliff` (keep trees ≥ 1 tile south of taller north cliffs so trunks never embed inside cliff faces).
  - Keep grass tufts strictly outside hollow-log and stump radii, keep mushrooms ≥ 1 tile clear of boulders/waterfall foam/stumps, and eliminate 0-neighbor isolated singleton tall-grass squares.

---

## Phase 2 — Texture, Lighting & Invariant Guardrails

1. **Non-repeating cliffs:** Use `256×64` (8-tile wide) textures mapped with `u0 = ((x + z * 3) % 8) * 0.125`. Avoid low-column `noise(32)` waves that accidentally alternate bright/dark every 2 tiles (`~96 px`). Anchor north cliff bases with a subtle sculpted 3D stepped stone footing collar across **all** lower-terrace neighbors (including `forest` tiles, so base shadows never stop abruptly mid-cliff).
2. **Seamless linear ambient occlusion (`edge_strip`):** When mapping a radial shadow texture (`ef_root`) onto a linear cliff-base `edge_strip()`, sample **only the horizontally uniform center stripe (`u = 0.48..0.52`, `v = 0.50..0.96`)**. Sampling `u = 0..0.5` stamps repeating dark-green semicircular arches along every tile. Keep contact shadows tight (`0.26–0.42` tiles at cliff bases, `1.10×` radius under props) so the meadow stays crisp and sunlit.
3. **Palette harmony:** Keep tall grass, ground turf, and tree crowns in one cohesive emerald family (avoid neon lime `#90E840` or washed-out pale yellow highlights); keep cliffs deep earthy walnut-umber; harmonize boulders with warm reddish-umber rather than bright peach/salmon; warm floating river logs (`ef_stone`/`ef_rings`) so they pop cleanly on cerulean water.
4. **Engine & animation invariants:**
   - Every visible texel of every animated water texture must oscillate across its cycle (`np.ptp(frames, axis=0) > 0` — keep oscillation amplitudes comfortably inside palette floor/ceiling bounds).
   - Respect `validate_chunk()` invariants: horizontal-only `ef_plank`/`ef_brush`/`ef_sod` floors (never use `ef_plank` on vertical sides of props or stair curbs), 48° canopy sightline clearance, `<= 0x40000` chunk model buffer, `<= 128 KiB` NSBTX VRAM, and byte-exact `--check`.

---

## Phase 3 — Fast Build, Automated Checks & Independent Critic QA Loop

1. **Regenerate map assets & run fast incremental macOS build (~5–10s, no Meson reconfigure):**
   ```bash
   ~/.venvs/desmume/bin/python tools/<route>/build.py --write --check
   DEPS="$(cd ../pokeplatinum-macos-deps && pwd)"
   env LIBRARY_PATH="/opt/homebrew/lib:$DEPS/prefix/lib" CPATH="/opt/homebrew/include:$DEPS/prefix/include" ninja -j8 -C build_macos
   ```

2. **Run all automated guardrails before capturing screenshots:**
   ```bash
   python3 tools/dazzling/test/static_checks.py
   # When the route has animated water:
   ~/.venvs/desmume/bin/python tools/<route>/check_water.py
   ```

3. **Capture 5 live `1024×576` Metal GPU screenshots covering every key landmark:**
   - Run headless Metal with `SIM_RENDERER=gpu SIM_FX_TEXPACK=1 SIM_FX_GEN5_CAMERA=1 SIM_HEADLESS_INTERACTIVE_FX=1` (`driver.Settings(..., hud_hd=True, scale=2)`), warping to 5 representative spots (e.g., hero vista, landmark close-up, multi-tier terrace/pool, crossing/props, bridge/basin) and stepping 30 frames before capturing.
   - Always inspect all 5 PNGs yourself in parallel with the critic.

4. **Spawn a separate, independent visual critic sub-agent (`gemini-4-neon`) every round:**
   - Have the critic read `/tmp/<biome>_ref_crop.png` plus all 5 live PNGs.
   - Explicitly list immutable gameplay entities from `events.json` (Cut trees, Poké Balls, trainers, story NPCs/tablets) as exempt from defect penalties.
   - Score strictly out of 10 across **6 categories** (as a real 3D Gen 4/5 tile-grid Metal engine rendition):
     1. **Layout & Landmarks**
     2. **Palette & Mood**
     3. **Hero Landmarks** (e.g., Stacked Giant Stumps / Tower / Bridge)
     4. **Cliffs & Boulders**
     5. **Grass, Ground & Foliage**
     6. **Water & Waterfalls** (or route-specific focal feature)
   - Require `VERDICT: PASS` **only** when **every single category scores ≥ 9 / 10** with **zero visual bugs, clipping, or z-fighting**.
   - On `REJECT`, fix every concrete defect by exact pixel region and repeat until `PASS`.

5. **Deliver cleanly:**
   - Commit and push to a dedicated feature branch (`git push -u origin HEAD:refs/heads/feat/<route>-redesign` — never merge/push to `main` without explicit owner authorization, and never touch upstream).
   - Upload the final showcase PNGs via `meta artifacts.artifact create --file=file:///... --library-filing=skip` and embed them with `![alt](/api/attachments/view?file_id=<id>)`.
   - Provide the exact `open "<repo>/build_macos/Dazzling Platinum.app"` command for local testing.
