# HD-2D remaster

The field gets a sun that casts, water that knows where it is, contact
shading under walls, warm pools of light after dark, and a soft diorama edge.
Platinum already did most of the time-of-day work, with fifteen area lighting
templates and a skybox that carries its own dawn and dusk palettes, so this
lane doesn't grade over the top of that art. It adds direction, contact, and
localized light, and the numbers stay gentle because they're sitting on
finished pixel art.

Everything runs on the 3D scene target before the 2D composite. Menus, text,
and dialogue never see blur, bloom, or grading, and battles don't arm a field
frame at all, so they take the exact stock path without knowing this lane
exists. Turning the remaster off is also the exact stock path: there's no
capture cost and no identity shader, which is what keeps the headless goldens
byte-identical.

## Before and after

Pairs below come from `tools/dazzling/remaster_shots.py` at internal scale 4
in the wide layout, downscaled to 1280-wide JPEGs for the repo, since 1280-wide PNGs came to 17 MB. The stock side runs
with `SIM_FX_WATER=0`, because the old blue-colour water pass is off by
default in the shipped game and leaving it on would flatter the comparison.
Both sides carry the headless `>> MAX` badge and the wide panel tab; they're
present-stage cosmetics, and they're pixel-identical either way.

### Jubilife by day

| Stock | Remastered |
|---|---|
| ![Jubilife day, stock](shots/01_day_jubilife_pokecenter_before.jpg) | ![Jubilife day, remastered](shots/01_day_jubilife_pokecenter_after.jpg) |

Buildings and trees cast toward the camera, and the contact shading at wall
bases is most of what makes the plaza stop looking pasted on.

### Route 202 at golden hour

| Stock | Remastered |
|---|---|
| ![Route 202 golden hour, stock](shots/12_golden_route202_open_before.jpg) | ![Route 202 golden hour, remastered](shots/12_golden_route202_open_after.jpg) |

17:30 still has a low warm sun to work with. The stock templates are already
deep dusk by 18:00, so golden hour sits before that on purpose.

### Jubilife Pokemon Center at night

| Stock | Remastered |
|---|---|
| ![Jubilife Center night, stock](shots/01_night_jubilife_pokecenter_before.jpg) | ![Jubilife Center night, remastered](shots/01_night_jubilife_pokecenter_after.jpg) |

Night is where point lights earn their keep. A blurred lamp can make a halo,
but it can't put a pool on the pavement below it or wrap onto a nearby sprite.

### Route 218 bridge

| Stock | Remastered |
|---|---|
| ![Route 218 bridge, stock](shots/04_day_route218_east_bridge_before.jpg) | ![Route 218 bridge, remastered](shots/04_day_route218_east_bridge_after.jpg) |

The bridge shadow lands on real water, and the caustics die underneath it
instead of sparkling through. A blue roof can't get this treatment, because
water comes from exact texture names rather than colour.

### Canalave skybridge

| Stock | Remastered |
|---|---|
| ![Canalave skybridge, stock](shots/06_day_canalave_skybridge_before.jpg) | ![Canalave skybridge, remastered](shots/06_day_canalave_skybridge_after.jpg) |

![Canalave skybridge at night, remastered](shots/06_night_canalave_skybridge_after.jpg)

The skybridge is the stress case for height. Lamps have to light the deck
they're standing on without lighting the roofs below or above them, and the
distance haze has to start well past anything the shot is framing.

### Eterna, day and night

| Stock | Remastered |
|---|---|
| ![Eterna falls day, stock](shots/10_day_eterna_falls_wide_before.jpg) | ![Eterna falls day, remastered](shots/10_day_eterna_falls_wide_after.jpg) |
| ![Eterna falls night, stock](shots/10_night_eterna_falls_wide_before.jpg) | ![Eterna falls night, remastered](shots/10_night_eterna_falls_wide_after.jpg) |

Forest maps get canopy dapples by day and fireflies after dark, both as
world-space scene passes rather than a screen overlay.

### Indoors and dialogue

| Stock | Remastered |
|---|---|
| ![Indoor Pokemon Center, stock](shots/13_day_indoor_pokecenter_before.jpg) | ![Indoor Pokemon Center, remastered](shots/13_day_indoor_pokecenter_after.jpg) |
| ![Night dialogue, stock](shots/15_night_jubilife_dialogue_before.jpg) | ![Night dialogue, remastered](shots/15_night_jubilife_dialogue_after.jpg) |

Interiors get no shadow map, clouds, or tilt-shift, because no roof or cave
shell can cast a sensible shadow. Contact shading, a little bloom on screens,
and a gentle grade are the whole treatment. The dialogue box stays crisp even
at the bottom of a blurred frame, since 2D composites afterwards.

### Battle

![Wild battle, remaster on](shots/20_day_battle_wild_route202_after.jpg)

Untouched, and not by special-casing: nothing arms a remaster frame outside
the field, so the battle renderer never sees this lane. Both battle shots in
the final set are byte-identical to their stock counterparts, which is why
there's one image here rather than a pair.

## How a frame renders

The game owns what the scene is, and the SDL GPU backend owns how that looks.
`src/fx_remaster.c` builds one frame struct per field draw, with the clock,
biome, weather, camera basis, sun, preset numbers, and entrance lights, then
tags each draw group as world, character, sky, or effects. The contract
between the two sides is `subprojects/libntr/include/simulator/sim_remaster.h`,
and the renderer itself is
`subprojects/libntr/libraries/sim/src/render_gpu/fx_remaster.cpp` with shaders
under `libraries/sim/src/gpu/shaders/remaster_*`.

```text
recorded draws --> MRT geometry (colour + position + normal/UV + class)
               --> sun shadow map, alpha-tested, character proxies
               --> lighting + emissive --> selective bloom
               --> tilt-shift --> motes and fireflies --> grade
               --> the real G3 target, before the 2D composite
```

The geometry pass is one MRT replay of the recorded draws, so depth, discard,
ordering, and the player occluder behave exactly as the stock colour pass
does. A second replay with equal depth would lose transparent water, which
never writes depth. Capture happens while the position matrix is still live
in G3 command processing, and the draw tag and material class latch into the
draw call at flush time, which matters because transparent draws only reach
the renderer at the end of the frame. Culling and lighting work from captured
view positions and the camera basis the game supplied, never from guessed yaw
and pitch, so stock, Gen 5, scenic, and roll cameras all shadow without
special cases.

The sun deliberately sits in the northern half of the sky. The camera looks
north, and a southern sun would drop nearly every building and tree shadow
behind its caster, where nobody can see the main selling point. The stock
skybox supports the fiction anyway, since it draws both its sun and its
crescent moon close to north. The shadow map is a fixed 1280-unit box, so
texels don't breathe as the camera moves, at 2048 on macOS and 1536 on iOS.
Receiver-plane bias keeps the epsilon well under a unit, which is why trunks
and feet keep their contact instead of peter-panning.

Characters cast through a CPU yaw-rotated proxy of their own quad, on top of
the stock blob that stays as contact. Pitched tree cards get a proxy too: the
map tools lean Gen 5 cone and sakura cards back to face the camera, and that
lean nearly cancels a northern sun's shadow, so the proxy stands each such
triangle upright about its lowest edge. Props just offscreen can still cast,
because the game skips its camera frustum test for anything inside the shadow
box.

Material classes come from exact texture names at upload time, in a table in
`src/fx_remaster.c` built from the real asset sets: 87 map texture sets and 72
prop sets hold 2,430 unique names, and every entry is one of them. There's no
substring matching and no colour heuristic behind it. `searock` is boulders,
`tv_01` through `tv_16` are the TV station's floors rather than televisions,
and mixed building atlases stay unclassed, because calling `pcloof` a window
would stop the whole Pokemon Center receiving shadows. Easy3D registers every
uploaded texture, including class 0, so reused VRAM can't keep a stale class.

Point lights come from two sources, capped at 24 nearest the target. The
renderer clusters lamp-class vertices on the CPU, which covers lamps baked
into custom chunk models as well as stock props and needs no prop table. The
game supplies Pokemon Center and Mart entrances from a loaded-prop scan,
because a Center's lit glass shares an atlas with its roof while the prop
knows exactly where the building is. Bloom reads only the emissive buffer the
lighting pass wrote, with no luminance bright pass over the scene, so white
walls, snow, and the moon can't bloom. Sprites take no halo at all.

Presets interpolate by minutes since midnight, keyed to the area lighting
templates rather than the five gameplay time-of-day buckets. Morning starts at
04:00 and twilight runs until 19:59 in gameplay terms, yet the common outdoor
templates are still nocturnal at 04:30 and essentially nocturnal again by
19:30, so a bucket-keyed preset would put sunrise shadows on a dark map.
Weather modifies the interpolated preset instead of replacing it, so a rainy
twilight is still a twilight. Preset changes across seamless map boundaries
blend over about two seconds; doors snap, since they already fade.

## What this replaced

The prior-art branch (`feat/hd2d-remaster-visuals`, commit `1b1391ff9`) was
three screen-space passes over the composited frame plus the DS depth target:
a ground-plane shadow and AO heuristic, a threshold bloom, then tilt-shift,
haze, and a grade. It proved the look was worth having, and several of its
judgements survive here, including the outdoor exceptions for forests and
lakes, the biome lists, the caustic web maths, and the damped bloom composite.
The renderer underneath it couldn't be fixed into correctness, for reasons
that all come back to not knowing where anything is.

- A depth heuristic can't cast. It can only darken ground near something that
  protrudes in front of a locally estimated plane, so shadows had caps to stop
  a foreground roof smearing across the screen, characters couldn't cast, and
  nothing could shadow water properly. Its full day shadow also landed near
  `(0.54, 0.61, 0.79)`, which is why it felt heavy and blue.
- Working over the composite means UI protection is a rectangle test. The
  prior passes carried view and panel rects and clamped every tap inside the
  main screen; rendering the scene target before the 2D composite makes that
  whole category of bug impossible.
- A luminance and chroma bright pass guesses at emissives. Material classes
  don't have to guess, and point lights can place a pool on pavement in a way
  no blurred halo can.
- Screen-space patterns swim. Caustics, clouds, and dapples now evaluate on
  world tiles, so they stay with the pond when the camera moves.

Two older passes also turn off while the remaster actually renders. The
generic blue-colour water mask is the thing material-masked water always
wanted to be, and running both would ripple Canalave's blue roofs on top of
correct water. Weather kind 4, the screen-space canopy shafts, gives way to
world-space dapples and fireflies. Real weather and the bespoke route auras
stay, and the remaster modifies its own preset around them. Arbitration keys
off whether a remaster frame will really render, not the config flag, so the
Distortion World, the GL backend, and internal scale above 6 don't lose the
older passes to a replacement that isn't running.

That arbitration needed a per-frame sync (`FxWeather_SyncMap`), because map
changes aren't the only way the field arrives somewhere. Continue skips the
map-change hook, Distortion World zone changes take their own path, Defog and
Flash clear weather mid-map, and Options toggles land without any map change.

## Turning it on and off

`RemasteredGraphics` in `sim_config_prj.ini` defaults to true in the app. The
wide Options menu carries it as REMASTERED at the top of the FX tab, and the
change lands on the first frame back in the field, because the field reads the
config field every frame and reconciles the weather and water passes with it.
Remastered graphics took the water reflections row: six toggles and Close fill
that tab, and the remaster supersedes the blue mask. `WaterReflections` still
works from the ini file and `SIM_FX_WATER` for anyone comparing the two, as
long as the remaster is off.

`SIM_FX_REMASTER=0` or `=1` wins outright over the file and over headless.
Headless runs without that exact `=1` are always off, `SIM_HEADLESS_INTERACTIVE_FX`
included, and `SIM_CONTROL=stdio` counts as headless too, since a lockstep run
that never set `SIM_HEADLESS` must not get the app default. That's the whole
golden story: the scenario suite doesn't ask for the remaster, so it never
arms, and a disabled lane doesn't even split a draw batch.

The Distortion World never arms a frame. A sun doesn't make sense there, and
neither does a tilt-shift diorama of a place with no consistent down.

## Debug views and tuning

Every failure mode in this pipeline is easier to see than to infer, so the
renderer can show its G-buffer instead of the picture:

```sh
SIM_FX_REMASTER_DEBUG=pos|normal|class|shadow|emissive
```

`shadow` keeps cast shadow and cloud coverage in separate channels even though
the picture combines them, because telling them apart is the point. `class`
is the first thing to check when water or a lamp looks wrong: if the texture
isn't in the table, nothing downstream can save it.

Tuning is multipliers rather than absolute replacements, so a tuning session
can't accidentally become a second preset system:

```sh
SIM_FX_REMASTER_TUNE=shadow=1.2,ao=0.8,points=1.5
```

The keys are `shadow`, `ao`, `cloud`, `dapple`, `water`, `bloom`, `points`,
`dof`, `haze`, `motes`, and `grade`, clamped to 0 through 2.5 and parsed
once. Malformed values get a message on stderr and keep the default, since
`atof` would otherwise turn `full` into 0. There's deliberately no visual-time
override. `SIM_FIXED_RTC` keeps the area lights and skybox honest with the
preset, while a fake clock inside the renderer wouldn't.

To add a texture, put its exact name in `sTextureClasses` in
`src/fx_remaster.c`, sorted for `bsearch`, and check the pixels rather than
the name. The first screenshot round re-sorted several shoreline names that
way, because shore foam mixes toward near-white and anything misfiled there
glows. Dedicated textures only; a mixed atlas belongs in no class.

## Capturing screenshots

```sh
python3 tools/dazzling/remaster_shots.py --out /tmp/dp-shots/before --remaster 0 --env SIM_FX_WATER=0
python3 tools/dazzling/remaster_shots.py --out /tmp/dp-shots/after  --remaster 1 --env SIM_FX_WATER=0
python3 tools/dazzling/remaster_shots.py --out /tmp/x --times night --scenes jubilife
python3 tools/dazzling/remaster_shots.py --list-scenes
```

The tool runs one headless process per time of day, since the RTC is fixed at
process start, and drives twenty scenes in a pinned order with fixed step
counts. A full stock run and a full remastered run therefore land on identical
frames: same NPC wander phase, same water animation phase, same simulated
clock at every shot. That guarantee only holds for runs with the same
`--times` and `--scenes` selection, because a filtered run reaches a scene at
an earlier absolute frame. The manifest records the frame of every shot so
mismatched comparisons are obvious, along with map, tile, RTC, seed, effective
env, which FX passes actually ran, and perf telemetry.

Scene order is part of the determinism contract. Appending a scene is safe;
reordering shifts the frame, and therefore the effect phase, of everything
after it. Effect time comes from field frames rather than a wall clock, which
is why these shots repeat exactly and why a paused field freezes its water
with it.

## Performance

On an M4 Max at internal scale 4, the remaster holds 60 fps in the field with
a lot of room to spare. The final 37-shot set's median frame was 4.66 ms CPU
and 4.50 ms render, against 3.44 and 3.26 ms for the same shots with the
remaster off. The worst still was the golden-hour Route 218 bridge at 5.70 ms
CPU and 6.03 ms render, and Canalave's drawbridge, skybridge, and overlook all
sat between 5.2 and 5.9 ms. Each of those is a single last-frame sample from a
headless run, so they're noisy; a walking Canalave run through the review
measured 5.02 ms on against 4.17 ms off, which is the number to trust for
motion. All of it is well inside a 16.7 ms budget, but none of it is an iOS
measurement, and scale 6 hasn't been profiled either.

CPU is the real budget here, because the simulator already processes every
display list in software. Each vertex arena streams once per frame and the
geometry and shadow passes share it, the shadow pass wants exactly one
pipeline, and capture only runs while the game has armed a field frame.
Targets allocate lazily, so a session that never arms the remaster doesn't pay
for a G-buffer.

## Known limits

- **`cn_lamp` is more than lamps.** Canalave's tools use that one texture for
  streetlamp glass, the lighthouse lantern room, skyline window accents, and
  decorative dashes on the yacht. The renderer demotes tall lamp clusters,
  which stops stacked windows and yacht dashes outshining the bridge beside
  them, but a height heuristic isn't a material. Splitting `cn_lamp` in
  `tools/canalave/` so real lamp glass has its own texture is the proper fix,
  and it needs the Canalave maps rebuilt.
- **Waterfalls stay pale at night.** The stock falls curtain is unlit and
  already near-white, day and night, so the shader can only darken between
  streaks for contrast. Falls also sit out the canopy shade, rain rings, and
  lamp specular that surface water gets. Making night falls read properly
  means relighting the curtain itself, which is map art and template work
  rather than a shader tweak.
- **Contact AO can crawl in motion.** It's twelve fixed screen-space taps at a
  world radius, with no per-pixel rotation, so it doesn't shimmer against
  pixel art in a still. As the camera moves the taps sample different geometry
  at wall bases, and without temporal accumulation that can read as a slow
  crawl. Temporal history would fix it and would also put headless determinism
  at risk, so it hasn't been worth it.
- **The classic layout has no FX tab.** REMASTERED lives in the wide Options
  menu, and the classic menu offers no FX toggles at all. Players in vertical
  or horizontal layout still get the remaster by default; they just have to
  switch layouts, or edit `sim_config_prj.ini`, to turn it off.
- **OpenGL gets stock.** The scene passes only exist in the SDL GPU backend,
  so `Renderer=gl` never arms a frame. Internal resolution scale above 6
  doesn't either. In both cases the older weather and water passes keep
  running, because arbitration asks whether a remaster frame will actually
  render. iOS is Metal-only and gets the full pipeline with a smaller shadow
  map.
- **There's no planar reflection.** Water gets cast and cloud shadow on its
  base tiles plus caustics, glints, foam, and rain rings from the material
  mask. A reflected skyline isn't in this lane, and the blue-mask pass that
  faked one isn't coming back for it.
- **Point lights aren't shadow-mapped.** Short radii, normal weighting, and a
  per-light roof gate hide the worst leaks, but a lamp can still light ground
  through a thin fence. The cap is 24 lights nearest the target, with
  hysteresis so two lamps at equal range don't swap a full pool back and forth
  as the player crosses their midpoint.
- **The animation clock wraps.** No effect period divides the wrap, so it's a
  visible reset of clouds, caustics, and fireflies. At 32768 seconds that sits
  nine hours of continuous field time away, which is as much as float spacing
  allows comfortably.
