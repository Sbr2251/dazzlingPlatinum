---
name: gen5-route-redesign
description: Step-by-step playbook for redesigning a Dazzling Platinum route, forest, or landmark with pro NDS mapcraft, a pass/fail structure gate on height and continuity judged from an undecorated blockout, real Gen 5 asset mining, 3D geometry & shader guardrails, choreographed dynamic cameras, optional native Black 2 BGM import, mandatory live script/cutscene verification, and an independent visual critic QA loop until the structure gate passes and all 6 categories score >= 9/10.
---

# Gen 5 / Pro NDS Route Redesign Playbook

Use this skill whenever redesigning a Dazzling Platinum overworld route, forest, bluff, sanctuary, or dungeon — either matching a **Pokémon Iridium / Black 2 / White 2** reference screenshot or executing a ground-up pro NDS map overhaul.

---

## Structure Gate — Height and Continuity (Pass/Fail, Before Any Art)

Height and continuity matter more than everything else in this playbook. They are a gate, not a score: good props, lighting
or camera work can't make up for a flat or disconnected route. **A route that fails either half is a REJECT with an overall
score of at most 3/10, whatever the six category scores say.** Never average them away.

**The method** follows sauceyaTTa's [How to Make NDS Maps like a PRO](https://www.youtube.com/watch?v=HKV8oCUtTzo):
1. **One idea and one feeling** for the whole route (1:06). Write it in one sentence before drawing anything.
2. **Overall shape first** (2:44), with a single plain tile. No props.
3. **Terrain next** (4:05). Ask what the land would look like if nobody had built anything there. Start with one-tile slopes.
   Height the player only looks at is welcome, but the way through must also climb and descend.
4. **Then the trail and its points of interest** (6:29), building towards one focal point near the end.
5. Details, camera and music come after the shape is approved. Expect to redo the heights several times.

**Build a blockout:** heights, cliffs, water, trail, steps, and buildings at their real size to set the scale. No trees, props,
flowers, lamps or fences. It must be playable in the real game. `tools/verity_bluffs/build_blockout.py` is the worked example.

**Half 1, height and flow (measured).** Add the route to `ROUTES` in the tool, then run it on the blockout and again on the
finished route. Exit code 0 is a pass:
```bash
python3 tools/mapcraft/route_structure_gate.py <route>
```
| Check on the main way through | Limit |
|---|---|
| A flat way from entrance to exit | must not exist |
| Height range | at least 2 tiles, or 1 on routes of 80 steps or fewer |
| Climbs and descents of a full tile | at least one per 30 steps, never fewer than two |
| Longest run at one height | 32 steps |
| Longest run inside a straight 3-wide corridor | 24 steps |

If a route fails, change the shape. Don't loosen a limit to let it through; raise it with the owner instead.

**Half 2, continuity (judged by eye).** Walk the blockout from end to end, capture every 6 steps, and have the independent
critic answer each question with yes or no and a named capture. Any "no" is a fail:
1. Is it one landform? Every cliff, river and slope should carry on past the edge of the screen, not stop where a scene ends.
2. Does each area lead into the next? The next height, landmark or turn is in view before the current one is behind you.
3. Do ground colours and biomes change with the land, at a slope, cliff or bank, and never along a straight line or a chunk edge?
4. Could you name the route's one idea from the blockout alone?
5. Does it build to one clear high point or landmark, not a row of equal ones?

**The owner looks at the blockout before Phase 0's asset work starts.** Don't decorate a shape they haven't approved.

---

## Phase 0 — Reference Dissection, Pro Mapcraft Plan & Gen 5 Asset Mining (Before Any Code)

### 1. Apply Pro NDS Mapcraft Principles
With the structure gate passed, plan the finished route around these 7 pillars. They mix sauceyaTTa's advice with our own project rules:
1. **Asymmetric Focal Progression (Break Mirror Symmetry):** Design the route along the player's true story direction (e.g., East → West from Jubilife to Canalave) with distinct pacing beats: *Entry → Scenic Overlook Reveal → Crossing → Hero Climax Landmark → Cooldown Meadow / Side Terrace → Exit*. Avoid mirrored halves or dead-end filler piers.
2. **Multi-Tier Elevation, Walked and Framed:** The trail itself climbs and descends (see the structure gate). Around it, use deliberate foreground / midground / background height tiers (`h = 0.0 / 1.0 / 2.0 / 2.5`) plus non-walkable staggered 2–3-tier backdrop cliffs (`h = 2.0 / 4.0 / 6.0`), asymmetric waterfalls, raised outer edge skirts, and off-path coastal/scenic islets so the route feels nested inside a real world rather than floating on a flat mat.
3. **Odd-Width Architecture & Organic Off-Path Nature:** Make main paths, staircases, bridges, and centerpieces **odd-width** (`3`-wide roads/stairs/bridges, `3×3` fountains, odd-centered `15×15` islands) so arches, plaques, and focal silhouettes center cleanly on tile centers without half-tile awkwardness. Keep tall grass and wildflowers organic, scalloped, and tucked off the main path rather than boxy rectangles.
4. **Sightline-Clean Foreground Discipline:** Never place tall trees south of walkable roads, meadows, bridges, or focal plazas (`>= 2` tiles clearance south of every hero sightline). Frame foreground shorelines with low mossy boulders, 2–3 clustered upright mushrooms, wildflower patches, and fallen petals so the hero vista stays wide open.
5. **Choreographed Gen 5 Dynamic Camera Zones (`src/overlay005/field_camera_zones.c`):** Replace flat static cameras with 2–4 overlapping weighted camera zones (overlook reveal, bridge yaw sweep, hero plaza framing) with smooth gate/exit fadeouts (`fadeTiles = 2..3`) and zero void leaks at 16:9 widescreen.
6. **Smart Polygon & VRAM Allocation + Live Motion:** Spend polygon budget on hero silhouettes (sculpted statues, arched slatted bridges, multi-tier waterfalls, rounded rocks) while keeping VRAM `<= 160 KB` (well under the `384 KB` budget). Animate water, waterfall foam, plunge eddies, piling/shore ripples, and lantern flames via `fldtanime.narc`, and zone-code lantern/spirit flame colors by area mood.
7. **Atmospheric BGM Alignment:** When stock route music clashes with the redesigned atmosphere, import fitting native DS Day/Night themes (e.g., Black 2 SSEQ/SBNK/SWAR via the `tools/everspring/import_bw2_bgm.py` pipeline) and register custom field banks in `src/sound.c` (`BANK_BGM_*` allow-lists) while keeping `BANK_BASIC` programs intact for Bike/Surf/PokéRadar.

### 2. Crop Reference & Mine Real Gen 5 Pixel Art BEFORE Writing Procedural Noise
1. **Crop & zoom the reference first (when working from a reference screenshot).**
   - Save a clean cropped reference image (`/tmp/<biome>_ref_crop.png`) and generate a 4× zoomed tile contact sheet isolating: cliffs & footings, ground turf & tall grass, water/waterfalls/shorelines, hero landmarks, and small props.
   - Sample exact target hex ramps directly from the reference — never eyeball palettes from memory.
2. **Mine real Game Freak Gen 5 pixel art first:**
   - Check `tools/texpack/demo/TexturePack/by_name/` and build a Pillow contact sheet for candidate textures. Quantizing hand-pixeled Gen 5 art into your target biome's 16-color palette (`_load_quantized()`) beats procedural noise every time on crispness and texel density:
     - **Two-layer tall grass:** `c1_kusa_ec2.png` (base rosette) + `c1_kusa_ec1.png` (lifted sunlit blade tips). Keep `index 0` set to a rich meadow-shadow green (just slightly deeper than `ef_sod`) so outer patch borders stay organically scalloped while interior tiles knit together without checkerboard gutters. Never overwrite perimeter `0` pixels into solid opaque squares.
     - **Tree canopies:** `g5_54ki02bx.png` (lower/mid scalloped leaf tiers) + `g5_54ki02dx.png` (crown top) quantized at native `64×64` to the biome's palette. Avoid blurry procedural blobs or bleached crown spotlights.
     - **Waterfall splash foam:** `c2_taki_shibu_1.png` — **always zero the top 3 rows (`[:3, :] = 0`)** to eliminate its stray single-pixel floating white dot above the foam crest.
     - **Cliffs, boulders, water & bridges:** Inspect `*gake*`, `*iwa*`, `*Rock*`, `*taki_sakai*`, `*kawa*` before writing procedural rock. Always check lighting direction on extracted assets (top-lit crown → dark grounded base; e.g., raw `c2_Rock3_2.png` has inverted dark-top/light-bottom luminance and must not be mapped directly).

---

## Phase 1 — Layout, Elevation & 3D Geometry Rules

### 1. Hero Vista Composition & Gameplay Events
- Stage the route's signature landmark combination inside **one single 16:9 hero camera frame** rather than pushing landmarks apart with empty corridors.
- Preserve all required gameplay entities in `res/field/maps/<map>/events.json` (Cut trees, Poké Ball pickups, trainers, story NPCs/tablets, warp/coord events) and verify every entity's `y` matches its terrace height (`y == h + 1 if h else 0`). **Do NOT blindly keep stale NPC/trigger coordinates or scripts** when the map geometry changes — audit every story script and trigger in Phase 3.5!

### 2. Terraces, Cliffs & Recessed Staircases
- **Flush cliff/stair alignment:** Align terrace drop lines flush with stair heads so stairs never cut an excavated "cellar pit" into flat upper turf or project raw side walls onto flat lower turf. Always seal staircase foot risers and cheek walls down to the lower terrace height so zero dark void slivers appear at the bottom step.
- **Chunk boundaries:** Keep multi-tile stair inclines and hero statues strictly inside their 32×32 map chunk (`top + 2 * steps <= 64` for `0.5/tile` ramps; e.g., `x <= 95` for chunk 050).
- **Avoid DS affine UV shear on stairs & ground medallions:**
  - Never map striped wood onto foreshortened stair side walls or non-rectangular trapezoids — Nitro DS affine UV interpolation (`g3.vert` uses `w = 1.0`) turns trapezoids into diagonal crosshatch moiré. Use solid cliff rock cheeks on stair side flanks (`dx != 0`) and wood/tread textures only on front-facing step risers (`dz != 0`).
  - **Subdivide large custom ground decals (`1×1` per tile):** Never merge a multi-tile ground medallion or rose window into a single large quad/octagon — at low Gen 5 camera pitch (`-37°`), DS affine interpolation visibly shifts the decal center ~1.5 tiles south. Subdividing `1×1` per tile eliminates affine UV drift completely.
- **No overhanging props:** Never let a multi-tile prop start near a cliff edge and overhang the drop at the upper terrace elevation.

- **Add one tile to collision heights.** Height 0 in a built mesh (`GROUND_Y` in `nsbmd.py`) is world height 16, while collision
  planes count from world height 0. Without the extra tile everyone's feet sink into the ground, worst on slopes. Check with
  `mapdata.height_at` against a stock map (`STAND` in `tools/verity_bluffs/build_route.py`).
- **Cut joined cliffs into the same number of rows.** Where a bulging wall meets a ramp's wall, different row counts leave
  hairline black cracks (`courses` in `tools/verity_bluffs/vb_mesh.py`).
- **Look at the route from every map that touches it.** A bluff needs a drawn face on its outer edge, or the neighbouring town
  sees a black gap there. Capture from the neighbour's side too, and turn the camera away from a hard map seam.
- **Turf hangs over every cliff edge,** including where a dirt trail runs along it. A bare dirt edge reads as a cut slab.
- **Give the climax its own camera.** Pull back and lead toward it (`targetOffsetX` in `field_camera_zones.c`) so it's whole in
  view before the player arrives, and keep it in the middle while they pass.
- **One line of scenes reads as weaker than an interlocked route.** Add at least one optional way at another height that looks
  back at the main one, such as a path to the river under the bridge you just crossed.

### 3. Watertight Riverbanks & 45° Corners
- **Watertight bank seam:** Emit vertical bank walls at exact tile edges down to `low - 0.10`, and place top earth bevels strictly inside `[a, b]` above turf (`high + 0.015..0.012`) with zero corner extension barbs.
- **Zero dark corner miter seams:** Map riverbank top lips and diagonal corners strictly to pure warm rock/earth UVs (`v = 0.28..0.46`) — never include a cliff texture's dark grass-brow shadow row on riverbank rims.
- **Safe 45° inside-corner chamfers:** Keep 45° diagonal bevels strictly `< 0.50` (`0.42–0.46`) so adjacent corners never overlap and z-fight.
- **Zero crenellated shoreline teeth:** Emit full tile edge `a..b` with a smooth periodic wave so straight shorelines render as one continuous depth contour.
- **Smooth outer bends:** Avoid 1-tile river pits, stray 1-tile grass teeth behind bridge railings, or rapid 1-tile zigzags.

### 4. Waterfalls, Plunge Pools & Bridges
- **Multi-tier waterfalls:** Every tile inside a waterfall footprint (including intermediate terrace steps!) must use water ground material (`ev_water`) and emit animated `ev_falls` + `ev_foam` at **every** height drop, flanked by full-height stone cheek walls up to the upper brink so neither green grass ledges nor neighbor-map slivers peek through.
- **Flush cliff-matched waterfall cheeks:** Start falling water curves right near the true cliff brink (`z - 0.28`, never `z - 0.96`) framed by stone-only cheek walls (`<= cliff_top - 0.02`, never protruding knobs or green grass tabs).
- **Silky vertical curtains & crisp plunge pools:** Keep waterfall textures strongly vertical (avoid horizontal wave banding) with sparkling vertical side curtains extending to `y = 0`. Render plunge pools as crisp 2-band pixel-stepped concentric aqua ripple arcs (~75% waterfall width). **Never** use checkerboard `outer_dither` on horizontal water quads.
- **Bridges:** Subdivide bridge decks per tile (zero affine UV shear), use dark-water bank shadows (never green root decals), add solid timber end-sill abutments at both landings, and emit submerged pilings + white `ev_ripple` foam rings around **every** pier standing in water.

### 5. Sculptural Landmarks, Closed Small Props & `SNAP` Pitfalls
- **Keep small curved props & low water ripples OUT of `SNAP`:** Never run small curved meshes (boulders, coastal islets, mushrooms) or low water-surface decals (`ev_ripple` at `WH + 0.026`) through `1/16`-tile `SNAP` vertex quantization. `SNAP` flattens `WH + 0.026` down to `WH` (causing z-fighting that erases piling ripples) and mangles small curved silhouettes.
- **Explicit closed outward-wound geometry for boulders, islets & mushrooms:** Avoid generic `lathe()` calls on low-poly curved props (prone to pole/winding holes). Build explicit closed outward-wound rings + top cap triangles (`rock_crag`, `grass_islet`, upright separated 2–3 mushroom clusters), and keep `islet` radii strictly inside blocked tiles so nothing solid sits low over walkable water/land.
- **360° seamless cylindrical textures:** Any texture wrapped around boulders or pillars (`tex_rock`) MUST use 360° horizontally periodic shading with **zero dark border edges (`X == 0` or `X == W-1`)** — otherwise a pitch-black vertical seam sliver appears on the boulder flank.
- **Multi-tier stacked landmarks & anti-cloning:** Keep lower tiers' outer corners strictly inside upper footprints; verify CCW clip winding and Y-up triangle winding on custom cast shadows; vary boulder clusters, mushroom stem counts, and grass-tuft flips.
- **Mandatory clearance exclusions:** Enforce explicit tile-buffer checks (`near_stair`, `near_fountain`/`near_stump`, `near_rock`, `near_bridge`, `near_river`, `under_north_cliff`) and eliminate 0-neighbor isolated singleton tall-grass squares.

---

## Phase 2 — Texture, Lighting, Water FX & Invariant Guardrails

1. **Non-repeating cliffs:** Use `256×64` (8-tile wide) textures mapped with `u0 = ((x + z * 3) % 8) * 0.125`. Anchor north cliff bases with a subtle sculpted footing across all lower-terrace neighbors.
2. **Seamless linear ambient occlusion (`edge_strip`):** When mapping a radial shadow texture onto a linear cliff-base `edge_strip()`, sample **only the horizontally uniform center stripe (`u = 0.48..0.52`, `v = 0.50..0.96`)** so repeating semicircular arches never appear.
3. **Day/Night lighting harmony:**
   - Set `lit=True` on waterfall, foam, and eddy materials so they darken naturally into twilight/night blue instead of glowing full-bright day-cyan at 22:00!
   - Keep lanterns, crystal cores, and hero accents emissive (`lit=False`) so they glow warmly against nocturnal palettes.
4. **Screen-flip water mirror guard (`src/fx_weather.c`):** The generic `fx_water.frag` reflection flips screen Y (`ruv.y = 1.0 - quv.y`) onto blue water pixels. On routes where a solid island or bluff sits south of tall northern waterfalls, this stamps fake upside-down cyan reflections south of the island — disable `SIM_Water_Set(0)` for that `MAP_HEADER_*` in `src/fx_weather.c` while keeping weather particles (`SIM_Weather_Set(...)`) active.
5. **Engine & animation invariants:**
   - Every visible texel of every animated water texture must oscillate across its cycle (`np.ptp(frames, axis=0) > 0`).
   - Respect chunk invariants: `<= 0x60000` chunk model buffer (`MAP_MODEL_FILE_SIZE`), `<= 160 KB` target NSBTX VRAM (`<= 384 KB` hard budget), exact BDHC heights at tile centers and quarter steps, and byte-exact `--check-files`.

---

## Phase 3 — Fast Build, Automated Checks & Independent Critic QA Loop

1. **Regenerate map assets, then look at them in the running game.** For the iteration loop, live reload beats rebuilding and restarting: start `python3 tools/dazzling/live.py run --map MAP_HEADER_<ROUTE> --at x,z` once (it plays on a copy of the save), keep `python3 tools/dazzling/live.py watch` beside it, and each `--write` below shows up in the window within seconds, with you standing where you were. Models, collision and heights, textures, props, lighting, events (the game re-enters the map itself), encounters, scripts, text and `field_camera_zones.c` all ride it, so camera tuning especially no longer wants a restart. A broken archive is refused whole and the old map stays up, which makes it safe to save mid-experiment. Reach for the full build again when C code changed, when the number of maps or script members changed, for Distortion World archives, and before the screenshot round that the critic judges, because that round should come from a clean headless boot.
   ```bash
   ~/.venvs/desmume/bin/python tools/<route>/build_art.py --write
   ~/.venvs/desmume/bin/python tools/<route>/build_art.py --check-files
   python3 tools/dazzling/live.py build   # or leave `live.py watch` running
   # full build, when the cases above call for it:
   DEPS="$(cd ../pokeplatinum-macos-deps && pwd)"
   env LIBRARY_PATH="/opt/homebrew/lib:$DEPS/prefix/lib" CPATH="/opt/homebrew/include:$DEPS/prefix/include" ninja -j8 -C build_macos
   ```

2. **Run all automated guardrails before capturing screenshots:**
   ```bash
   python3 tools/dazzling/test/static_checks.py
   ```
   *(Includes `map_integrity`, `script_targets`, `event_scripts`, `bgm_restore`, etc.)*

3. **Capture live `1024×576` Metal GPU screenshots across BOTH Day & Night (when route has night lighting):**
   - Run headless Metal with `SIM_RENDERER=gpu SIM_FX_TEXPACK=1 SIM_FX_GEN5_CAMERA=1 SIM_HEADLESS_INTERACTIVE_FX=1` (`ScreenLayout=wide`, `scale=2`), covering every key vista, bridge, landmark, and time-of-day pass.
   - Always inspect all PNGs yourself in parallel with the critic.

4. **Spawn a separate, independent visual critic sub-agent every round:**
   - Have the critic inspect all live Day & Night PNGs (plus reference crop if porting a reference) at 2× zoom for seams, grass bars, boulder seams, neighbor map leaks, affine UV drift, night waterfall brightness, and prop grounding.
   - Settle the **structure gate** first: the tool's result plus yes/no answers to the five continuity questions. If either half fails, stop there: `VERDICT: REJECT`, overall at most 3/10.
   - Then score strictly out of 10 across **6 categories**:
     1. **Composition & Focal Progression** (or Layout & Landmarks)
     2. **Elevation, Cliffs & Waterfalls**
     3. **Architecture, Bridges & Hero Landmarks**
     4. **Props, Foliage & Ground Detail**
     5. **Camera Choreography & Framing**
     6. **Atmosphere, Lighting & Day/Night Harmony**
   - Require `VERDICT: PASS` **only** when the structure gate passes and **every single category scores ≥ 9.0 / 10** with **zero distracting visual defects**.
   - On `REJECT`, fix every concrete defect by exact pixel region and repeat until `PASS`.

---

## Phase 3.5 — Mandatory Interactive Script & Cutscene Audit Gate (DO NOT SKIP)

Visual screenshot tours often suppress story flags (`STATE = 1`) so viewpoints aren't hijacked — **which will completely hide broken triggers, awkward NPC facing, on-screen `RemoveObject` poofs, and leaked cutscene music!** Before declaring ANY map redesign done, audit every script in `res/field/maps/<map>/events.json` and `scripts.s`:

1. **Trigger Coverage & Anti-Bypass Check:**
   - Trace every walkable route past every `coord_event` on the redesigned layout. Can the player walk around the trigger behind a new fountain, cliff, or alternate bridge? If so, place triggers across **every** mandatory bottleneck (e.g., both East and West bridge landings) so the scene triggers reliably from every direction.
2. **Spatial & Narrative Alignment Check:**
   - Read the actual dialogue in `res/text/<map>.json`! Verify each NPC stands at a coordinate and `initial_dir` that matches what they are talking about (e.g., facing the shrine/statue they comment on, not staring away from it).
   - Whenever an NPC speaks *to the player*, ensure **both the NPC and the player turn to face each other** (walking the NPC directly up face-to-face, and using `AddFreeCamera` + `RestoreCamera` when triggered across a wide vista). Account for a **follower Pokémon** standing 1 tile behind the player so NPC movement never collides with the follower!
   - Also make direct interaction (`Route*_RivalTalk`, etc.) handle the full scene cleanly in case a player loads an existing save already inside the trigger zone.
3. **Clean Exit & BGM Restoration Check:**
   - **Never `RemoveObject` an NPC in plain sight on-screen.** Walk them briskly off-screen along verified unobstructed tiles — remember **16:9 widescreen shows ~11–12 tiles left/right of the player**, so walk at least 16–18 tiles past the player before `RemoveObject`!
   - **Every non-battle BGM override** (`CommonScript_SetRivalBGM`, `CommonScript_SetLookerBGM`, `CommonScript_SetFollowMeBGM`, `SetBGM`, `PlayMusic`) **MUST restore the map BGM** via `CommonScript_FadeToDefaultMusic` (or `PlayDefaultMusic`) on every exit path. Verified automatically by `static_checks.py` (`bgm_restore`).
4. **Mandatory Live Cutscene Smoke Test:**
   - Never rely solely on a viewpoint tour that sets `SCENE_STATE = 1`. Run a live headless test with the story trigger **armed** (`SCENE_STATE = 0` + required arc progress var), walking onto **every** entry trigger direction, verifying:
     - Garius / story NPC starts at the intended spot and walks face-to-face with the player,
     - all dialogue pages advance cleanly,
     - the NPC walks smoothly off-screen (capture a mid-walk-off screenshot!), and
     - after exit, the NPC is removed, state vars/flags update, and the player returns to field idle cleanly.

---

## Phase 4 — Deliver Cleanly

- Commit and push to a dedicated feature branch (`git push -u origin HEAD:refs/heads/feat/<route>-redesign` — never merge/push to `main` without explicit owner authorization, and never open PRs/issues against or push to upstream `cybervisi0n/pokeplatinum`).
- Provide clickable absolute file links, embed final showcase PNGs, and include the exact `open "<repo>/build_macos/Dazzling Platinum.app"` command for local testing.
