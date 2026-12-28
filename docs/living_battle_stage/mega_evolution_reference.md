# Mega Evolution camera and reveal

The [Boundless Black 2 preview](https://www.youtube.com/watch?v=2gn2A8uKlWg&t=55s)
uses two camera moves around one transformation. Start by getting the shot
and the silhouette readable with the effects turned down. The strongest
difference from our current sequence is how long the camera stays with the
new form before the battle UI returns.

## Implemented in the wide Gen 5 renderer

The [display task](../../src/battle/battle_display.c) drives one clock for the
[camera](../../src/battle/battle_gen5_cam.c), [sprite upload](../../src/battle/battle_stage.c)
and [effects](../../src/port/mega_cinematic.cpp). The [stream](../../src/battle/battle_stage_stream.c)
selects a temporary front view during the player turn. The normal battle
template retains its side. The 3D scene uses its own effects in place of the
legacy animation script. The classic renderer keeps the original SPA path.

The enemy shot has 12 entry ticks and 20 return ticks. The friendly shot
has 54 of each. The common sequence runs from the glint to tick 277.
The shell conceals the sprite at 76, the art changes at 89, the shell
breaks at 133 and the emblem appears at 199. Short mode advances two ticks
per update. A/B can jump ahead to the break or to the return after the break.
Trainer hand anchors are estimates from the available front poses. Missing
trainer art falls back to an off-screen source.

Run `tools/dazzling/test/run.py --game build_win64_release/main.exe --filter core_mega_both_sides`
to check the [two-Mega battle](../../tools/battle/specs/mega_gyarados_vs_garchomp.json).
The [scenario](../../tools/dazzling/test/scenarios/core_mega_both_sides.json)
checks the turn after both transformations. For the cinematic itself, use the GPU
renderer, wide layout and battle HUD with local Gen 5 assets beside the game
in `gen5_assets` or set `SIM_GEN5_ASSETS_DIR` to the asset directory. Confirm
`inspect gen5` reports `gen5: true` before comparing shots. The scenario can
also pass on the classic path, where the timing below does not apply.

## What the video shows

This is a double battle. Times are from the 60 fps video track. Frame zero
below is the bright cross-shaped glint on the subject, which is easy to
identify in both shots. Frame ranges are approximate visual landmarks,
not a claim about the other game's internal timers. Audio was excluded.

| | [Enemy, Charizard](https://www.youtube.com/watch?v=2gn2A8uKlWg&t=54s) | [Friendly, Gyarados (Gael)](https://www.youtube.com/watch?v=2gn2A8uKlWg&t=67s) |
|---|---|---|
| Entry | Around 0:55.4 the HUD slides off. The camera pushes past the near pair toward Charizard, staying on its front. | Around 1:07.7 the HUD leaves. A fast lateral sweep takes the camera around the near side. Gyarados narrows nearly edge-on and changes from back to front around 1:08.2. |
| Staging | Blastoise stays dimly visible at the right edge. Light trails arrive from the upper right, off screen. No trainer is visible in this shot. | The trainer passes behind Gyarados and settles at screen left. A light at the trainer's hand sends trails rightward into Gyarados. |
| Reveal | The camera makes room above Charizard as it raises its head. The emblem flares above its head, left of screen center. | The camera pulls back as Gyarados rises from a low pose. The trainer remains in the background. The emblem sits well above the raised head. |
| Exit | The snow returns from the ground up, then a short pullback restores the wide shot. Health bars begin returning around 1:00.5. | The snow returns while we still see the front. The camera swings back past the trainer and Gyarados turns edge-on again around 1:13.7. The Mega back sprite is in place before the HUD slides in around 1:14.1. |

### Shared sequence

| Frames from glint | Enemy time | Friendly time | Visible change |
|---:|---:|---:|---|
| 0 | 0:55.55 | 1:08.60 | Glint on the body. Small stars appear as the arena turns wine red. |
| ~18–48 | 0:55.85 | 1:08.90 | Light trails converge. A violet spiral grows in front of the darkening body. Ribbons wrap around it and pink flames rise at ground level. |
| ~60–84 | 0:56.55 | 1:09.60 | The spiral fills the frame around the subject, goes white and resolves into an opaque, shaded shell. |
| ~90–132 | 0:57.05 | 1:10.10 | Fine seams darken, widen and split. Rays intensify behind the shell, then the shot dims briefly. |
| **133** | **0:57.77** | **1:10.82** | White impact. Large shell pieces fly outward, exposing the new form as a dark silhouette with a bright edge. |
| ~158–166 | 0:58.18 | 1:11.23 | A narrow bright line travels up from the feet, restoring color below it. |
| ~166–198 | 0:58.32 | 1:11.37 | The fully colored sprite has time to pose against red rays. |
| **199** | **0:58.87** | **1:11.92** | A star flares over the head and the colored Mega emblem appears. It holds for about a second. |
| ~260–280 | 0:59.88 | 1:12.93 | The emblem clears. A bright-edged circular opening expands outward from the ground to reveal the normal arena. |
| ~297 / ~330 | 1:00.50 | 1:14.10 | The respective cameras are back in battle position. The HUD returns, followed by the result message. |

The first bright impact and the emblem flare are 66 video frames apart
in both shots. The longer friendly entrance and exit belong to the camera.
Keep the transformation itself on the same clock for either side.

## Original implementation and classic fallback

Source review at `03f76b951f`, including the checked-in particle archive
and the [player flash capture](../../tools/dazzling/test/references/visual/visual_mega_cinematic.bmp).
The capture shows a mostly white frame with part of the opposing health bar
visible. It cannot establish how the rest of the sequence plays.

* [The battle subscript](../../res/battle/scripts/subscripts/subscript_mega_evolution.s)
  already handles trainer dialogue, reaction text, Substitute, the concurrent
  animation and sprite tasks, and the final message. Preserve this ordering.
* [The animation script](../../res/battle/scripts/common_anims/mega_evolution.s)
  requests 35% distance and −8° pitch for the player, 55% and −4° for
  the foe. Both request a 40° orbit over 36 ticks and start a 20-tick
  return **at the burst**. In [the stage camera](../../src/battle/battle_stage_camera.c),
  `CanRunCamera` returns false when `SIM_Battle3D_IsEnabled()` is true.
  [The Gen 5 camera](../../src/battle/battle_gen5_cam.c) has a separate
  timeline. Its `BattleGen5Cam_NotifySubAnim` only selects a remap anchor.
* [The display task](../../src/battle/battle_display.c) chooses the sprite
  face from the battler's side in `BattleDisplay_ReloadFormSprite`.
  The friendly sprite stays a back view. `MegaCine_Center` uses two fixed
  screen points. `AffinePulse_Reveal` starts white, overshoots in scale,
  begins to unfade at tick 4 and brings health bars back at tick 21.
  The emblem starts at tick 14, so the HUD and emblem overlap.
* The script uses two 33-tick delays. Only emitters 0, 2 and 5 restart
  halfway through. In [the shipped archive](../../res/graphics/battle/particles/mega_evolution.spa),
  fill emitter 7 starts at 16 and lives for 20 ticks. Its opaque interval
  ends well before the full-length sprite hide at 60 and swap at 62.
  Emitter 5 is the rim. Replaying it does not renew the opaque fill.
  Short mode hides and swaps at 30 and 31, but the script still waits
  through both delays. A/B can advance the display task independently too.
* [The particle generator](../../tools/mega_evolution/make_mega_evolution_spa.py)
  still points to `res/battle/particles`. Redirecting its input directory
  to `res/graphics/battle/particles` in memory reproduced the checked-in
  6,612-byte archive byte for byte. Fix the input and output paths together
  before regenerating. The generator's 30 Hz comment predates the ungated
  script and emitter updates in [BattleAnimScript_WaitForDelay](../../src/battle_anim/battle_anim_system.c).

## Design goals and remaining coverage

1. **Give the selected battler one presentation clock.** Start it after
   the reaction text. Separate entry and exit durations from the shared
   glint, cover, break, color, emblem and return cues. Use the existing
   16-bit `cineFrame` or a wider counter for the whole sequence. The
   8-bit phase counter cannot hold 330 frames. Advance once per logic
   update. Derive both particles and the sprite task from the same cues,
   including short mode and skip. Keep the existing no-animation fallback
   and bounded wait if a renderer never reports ready.
2. **Build the two shots in the active camera.** Add a Mega shot to
   `BattleGen5Cam_Update`, with an enemy push and a friendly reverse angle.
   Keep the existing stage script as a fallback. For the friendly shot,
   preload the base and Mega front views from the project's sprite assets.
   Narrow the displayed quad at the crossing, change its displayed face,
   then widen it. Reverse this on exit to the Mega back. Keep battle side,
   targeting, form state and party data independent of this temporary view.
   If front art or trainer art is missing, use a guarded close-up or an
   off-screen light source. Resolve the trainer from the active battler.
3. **Project three points for the selected slot.** Use the visible body
   center for the shell and shockwave, the ground for the return wipe and
   the top of the posed sprite for the emblem. Use the Gen 5 projector
   and sprite bounds, including altitude and aspect ratio. Keep the last
   valid bounds while hidden, then refresh them for the new form. Leave
   room for the emblem by pulling back as the pose rises.
4. **Make the form swap invisible.** Keep an opaque shell from the white
   spiral through the last crack. Reload once while covered. At break,
   expose a dark silhouette under the fragments, then sweep a color mask
   upward about 25 frames later. Reuse the project's ribbons, fragments,
   emblem and pose animation. Reduce the full-screen flash and keep the
   title band and cut-in out of the subject's way. Hold the camera until
   the emblem clears, restore the arena, then return the HUD at home.
5. **Check the return to battle.** Capture both slots on both sides in
   doubles, a single battle and consecutive opposing Megas. Include a
   shiny, a tall or floating form, Substitute and a trainerless rogue
   Mega. Check normal, short, A/B skip before and after the swap, and
   animations off. Verify the correct face, one swap, no lingering emitters,
   restored lighting and text, and a playable next turn.

Extend [the visual scenario](../../tools/dazzling/test/scenarios/visual_mega_evolution_cinematic.json)
with cue-based captures at cover, the exposed silhouette, full color,
emblem and restored HUD. Its current screenshots only cover battler 0
and its note disagrees with the actual 330-step offset after the event.
Keep [the finish test](../../tools/dazzling/test/scenarios/core_mega_cinematic_finish.json)
for the return to gameplay. Check 4:3 and widescreen framing separately.
