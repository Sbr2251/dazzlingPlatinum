# Shelved 3D-Camera Scenic Overhauls (Canalave, Snowpoint, Sunyshore)

## Status: Stashed / Paused

These three city overhauls and their supporting low-angle 3D camera + horizon skybox engine work are **intentionally shelved** rather than merged into `main`.

**Why:** Dramatic low-angle horizon camera zones look jarring and inconsistent while the rest of Sinnoh still plays with the classic fixed top-down DS camera and flat map horizons. **Resume this work only if we undertake a broader game-wide 3D camera rehaul** (e.g., unified 3D camera movement, consistent horizon/skybox framing across routes and cities, and matching building/terrain proportions throughout the region).

---

## Where the Work Lives

All three overhauls and engine changes are preserved in two places:

1. **Local Git branch (recommended for resuming with full history):** `feat/canalave-skybridge`
   - `4b892329e7` — **Canalave City:** North Harbor Overlook Plaza, Canalave Skyway Gatehouse, Grand Twin-Tower Suspension Bridge (`MAP_681`), extended northern bay (`MAP_174`), Iron Island lighthouse/port skyline, 12 `cn_*` textures (`map_texture_set_015`), extended `FieldCameraZones`, 5-phase Time-of-Day `FieldSkybox`, behind-camera chunk culling in `land_data.c`, `SIM_DEBUG_HOUR` override in `rtc.c`, and 4D Sutherland-Hodgman near-plane clipping in `libntr` (`tools/macos/patches/libntr.patch`).
   - `64052aa222` — **Snowpoint City:** Grand Temple Avenue (`MAP_104`), frost-marble paving, Torii gateway, warm snow-lanterns, frost monoliths, 7-peak glacier mountain range, 6 `sp_*` textures (`map_texture_set_014`), and an Arctic live animated Aurora Borealis skybox mode (with temporary area-fog bypass for the sky dome).
   - `12c50e713d` — **Sunyshore City:** Solar Observatory Pier (`MAP_096`), photovoltaic glass deck, transparent cyan-trimmed railings, solar pylons + arch, sculpted distant Victory Road Waterfall Cliff & Pokemon League Grand Citadel, and 6 `ss_*` textures (`map_texture_set_013`).
2. **Git stash on `main`:** `stash@{0}`
   - Message: `On main: 3D-camera scenic overhauls (Canalave Skybridge, Snowpoint Aurora, Sunyshore Solar Pier) - resume on full 3D camera rehaul`
   - Contains the squashed diff of all 75 files from `main..feat/canalave-skybridge`.

---

## Reusable Engine Pieces (Worth Keeping in Mind for a Full 3D Rehaul)

Even if the individual city layouts are redesigned later, three technical pieces solved real engine limitations for low-angle 3D views:

- **4D near-plane clipping in `libntr` (`sim_g3_GlobalState.cpp:SubmitPolygon`):** Stock `sim_g3` masks `curVtx->w &= 0x00FFFFFF`, which wraps negative `w` behind the camera into large positive `w`, producing inverted ghost miniatures and stretched near-plane ribbons whenever pitch drops toward the horizon. Clipping against `z + w >= 0` (with a bit-identical fast path when all vertices are in front) eliminates both artifacts cleanly.
- **Rotation-only front-arc `FieldSkybox` (`src/overlay005/field_skybox.c`):** Renders time-of-day sky bands, clouds, sun, crescent moon, stars, and aurora through pure NitroSDK `G3_*` calls after `BillboardLists_Draw`, without modifying the renderer backend.
- **Normalized multi-zone `FieldCameraZones` (`src/overlay005/field_camera_zones.c`):** Extends `CameraZone` with pitch, yaw, distance, FOV, near/far clip, target Y/Z offset, and `horizonWeight`, using weighted-average normalization so overlapping zones cross-fade smoothly without double-adding deltas.

---

## How to Resume Later

From a clean working tree:

```bash
# Option A: switch directly to the preserved branch (keeps 3 clean commits)
git checkout feat/canalave-skybridge

# Option B: apply the stashed diff onto a new rehaul branch
git checkout -b feat/3d-camera-rehaul
git stash apply 'stash@{/^3D-camera scenic overhauls/}'
```

**Important when resuming:** Remember to re-apply the updated `tools/macos/patches/libntr.patch` to `subprojects/libntr` (specifically the near-plane clipping hunk in `libraries/sim/src/sim_g3_GlobalState.cpp`), then rebuild with `tools/macos/build.sh dev`.
