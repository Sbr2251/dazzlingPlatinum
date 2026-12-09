---
name: modern-port-architecture
description: Trigger automatically whenever designing or implementing maps, textures, UI screens, cameras, sprites, audio, scripts, or engine features in Dazzling Platinum, or whenever hitting a 2008 Nintendo DS hardware constraint.
---

# Modern Native-Port Architecture

## Core Principle: Native Apple Silicon / Metal First, Authentic Platinum Art

- **Deprecated DS target:** The Nintendo DS `.nds` ROM build is deprecated. Dazzling Platinum runs natively on **macOS (Apple Silicon)** and **iOS (arm64)** via **SDL3 + Metal** with abundant RAM, 16:9 widescreen displays, and programmable GPU shaders.
- **Keep the art, shed the hardware:** Preserve Platinum's authentic pixel-art aesthetic — tiles, fonts, sprites, palettes, and classic UI framing (never replace menus or HUDs with modern/flat ImGui redesigns) — while **actively shedding 2008 DS hardware limits** that only existed because of 4 MB main RAM, 128 KiB texture VRAM, 4:3 dual screens, and fixed-function 3D.

## Proactive Optimization Radar (Auto-Flag Checklist)

Whenever a task forces a workaround for an old DS paradigm, **explicitly flag the underlying architectural constraint to the owner** and propose a small, high-leverage native-port optimization. Clearly distinguish surgical, high-leverage wins from full-engine-rewrite overkill:

1. **Texture VRAM / Atlas Bottlenecks**
   - *DS workaround to avoid:* Fighting 64 KiB `.nsbtx` ceilings, duplicating textures into neighboring towns across seams, or suffering 4bpp palette crunch.
   - *Native-port optimization:* Use per-chunk texture fallback (`AreaDataManager` neighbor cache + expanded `SDK_PORT` VRAM pool) and name-based HD `TexturePack/by_name/<tex_name>.png` overrides instead of fragile hash-only 4bpp quantization.

2. **Dual-Screen / 4:3 UI Cramping**
   - *DS workaround to avoid:* Leaving blank or useless bottom screens, pillarboxing 2D skies (e.g., Distortion World), or squeezing 4:3 menus/maps/cutscenes.
   - *Native-port optimization:* Consolidate onto single-screen 16:9 (`SIM_WIDE_SCENE_MENU_SINGLE` / `SIM_WIDE_SCENE_FIELD` + `SIM_Wide_SetWide2DWidth(342)`) and add direct `SIM_Wide_PollMainTouch` click/tap selection on top of the original pixel art.

3. **2008 Map / Lighting / Camera Rigidity**
   - *DS workaround to avoid:* Flat `y=0` routes, steep `-56°` top-down cameras, unlit interiors, or foreground trees obscuring the player.
   - *Native-port optimization:* Use multi-tier elevation + smooth `BDHC`, `FieldCameraZone` glides, Gen 5 lighting curves, and Metal per-draw `allowOcclCutout` dithering.

4. **Automated Guardrails**
   - *DS workaround to avoid:* Relying on tribal knowledge after a subtle DS data-format footgun burns time (`groups.json` `headers` vs `maps`, leftover `altitudes`, missing neighbor textures, `0x8015` unswimmable water).
   - *Native-port optimization:* Codify the invariant into `tools/dazzling/test/static_checks.py` immediately so it can never recur.

5. **Future Optimization Candidates to Watch For**
   - True RGBA/8bpp direct GPU textures (bypassing 4bpp NSBTX packing for custom art).
   - Unified script/text hot-reload or JSON-driven map events.
   - Richer 60fps camera and animation interpolation.
   - Expanded save/flag tables beyond vanilla bit limits.
   - Native Metal post-processing (e.g., water reflections, dynamic point-lights on lanterns at night).

## Guardrail Against Overkill

- **Never propose rewriting core Nitro/Platinum gameplay subsystems** (`LandDataManager`, `MapObject`, `BattleSystem`, `scrcmd` VM) from scratch.
- Keep the rock-solid C gameplay core intact and apply targeted, reversible `#ifdef SDK_PORT` and Metal-port upgrades.
