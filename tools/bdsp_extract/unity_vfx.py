#!/usr/bin/env python3
"""Clean-room BDSP battle particle flipbook & texture atlas extractor.

Reads legally user-dumped Pokemon Brilliant Diamond / Shining Pearl unpacked
RomFS Unity AssetBundles under <romfs>/Data/StreamingAssets/AssetAssistant/Effects/:
  - effect_common (shared battle particle textures)
  - effect/prefab/battle/ew053_fire_*   (Flamethrower fire flipbook, smoke, mask)
  - effect/prefab/battle/ew033_*        (Tackle speed-lines, ground dust, cartoon hit-mark)
  - effect/prefab/battle/ef_b_ball_throw_01 (Poke Ball throw ribbon tail)
  - effect/prefab/battle/ew056_*        (Water splash, droplets, hit starburst)
  - effect/prefab/battle/ew058_*        (Ice snowflake crystal, frost shatter)
  - effect/prefab/battle/ew085_*        (Electric lightning bolts, star flash)
  - effect/prefab/battle/ew094_*        (Psychic ripple ring, distortion ribbons)
  - effect/prefab/battle/ew247_*        (Shadow/Ghost billowing wisp, dark flash)

Outputs (into an UNTRACKED directory, e.g. ~/dz-team/bdsp3d-assets/vfx/):
  - vfx_atlas.png   1024x1024 packed RGBA battle particle atlas
  - manifest.json   Exact UV rects, flipbook grid counts, and provenance metadata

Optional:
  --contact-sheet <path.png>  Saves a labeled visual preview of the packed atlas.

ZERO copyrighted assets or keys are stored in this repository.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageDraw
import UnityPy


ATLAS_WIDTH = 1024
ATLAS_HEIGHT = 1024


@dataclass(frozen=True)
class VfxTextureSpec:
    key: str
    category: str
    bundle: str  # relative to AssetAssistant/Effects/
    unity_name: str
    # Target placement inside the 1024x1024 atlas: (x, y, w, h)
    rect: tuple[int, int, int, int]
    cols: int
    rows: int
    # Optional horizontal frame subsampling (e.g. 1 = keep all frames)
    src_cols: int = 0


def build_vfx_specs() -> list[VfxTextureSpec]:
    """Canonical 1024x1024 BDSP battle particle atlas layout (zero overlap)."""
    return [
        # --- Row 0 (y=0..128): Fire flipbook + Contact dust fan ---
        VfxTextureSpec(
            key="fire_flipbook",
            category="fire",
            bundle="effect/prefab/battle/ew053_fire_splash",
            unity_name="fxpt_2_fire009_m",
            rect=(0, 0, 512, 128),
            cols=4,
            rows=1,
        ),
        VfxTextureSpec(
            key="contact_dust",
            category="contact",
            bundle="effect/prefab/battle/ew033_at_bgkem",
            unity_name="fxpt_2_wind001_m",
            rect=(512, 0, 512, 128),
            cols=4,
            rows=1,
        ),
        # --- Row 1 (y=128..256): Contact hit-mark + Contact speed-lines ---
        VfxTextureSpec(
            key="contact_hitmark",
            category="contact",
            bundle="effect_common",
            unity_name="fxpt_2_hit014_m",
            rect=(0, 128, 512, 128),
            cols=4,
            rows=1,
        ),
        VfxTextureSpec(
            key="contact_speedlines",
            category="contact",
            bundle="effect_common",
            unity_name="fxpt_2_hit003_m",
            rect=(512, 128, 512, 128),
            cols=4,
            rows=1,
        ),
        # --- Row 2 (y=256..384): 8-frame main BDSP fire torrent sheet (1:1 native) ---
        VfxTextureSpec(
            key="fire_main",
            category="fire",
            bundle="effect_common",
            unity_name="fxpt_2_fire005_m",
            rect=(0, 256, 1024, 128),
            cols=8,
            rows=1,
        ),
        # --- Row 3 (y=384..512): Water hit + Ice burst + Water splash ---
        VfxTextureSpec(
            key="water_hit",
            category="water",
            bundle="effect/prefab/battle/ew056_hit",
            unity_name="fxpt_2_hit011_m",
            rect=(0, 384, 512, 128),
            cols=4,
            rows=1,
        ),
        VfxTextureSpec(
            key="ice_burst",
            category="ice",
            bundle="effect/prefab/battle/ew058_muzzle",
            unity_name="fxpt_2_hit010_m",
            rect=(512, 384, 512, 64),
            cols=8,
            rows=1,
        ),
        VfxTextureSpec(
            key="water_splash",
            category="water",
            bundle="effect/prefab/battle/ew056_ground",
            unity_name="fxpt_2_water007_m",
            rect=(512, 448, 512, 64),
            cols=8,
            rows=1,
        ),
        # --- Row 4 (y=512..640): Smoke + Contact shock + Ball trail + Elemental singles ---
        VfxTextureSpec(
            key="smoke_flipbook",
            category="fire",
            bundle="effect/prefab/battle/ew053_fire_hit",
            unity_name="fxpt_2_smoke005_m",
            rect=(0, 512, 256, 128),
            cols=2,
            rows=1,
        ),
        VfxTextureSpec(
            key="contact_shock",
            category="contact",
            bundle="effect/prefab/battle/ew033_at_srash01",
            unity_name="fxpt_2_shock601_u_02",
            rect=(256, 512, 128, 128),
            cols=1,
            rows=1,
        ),
        VfxTextureSpec(
            key="ball_trail",
            category="ball",
            bundle="effect_common",
            unity_name="fxpt_0_tail003_m",
            rect=(384, 512, 128, 128),
            cols=1,
            rows=1,
        ),
        VfxTextureSpec(
            key="ice_crystal",
            category="ice",
            bundle="effect/prefab/battle/ew058_hit_ice",
            unity_name="fxpt_0_ice001_m",
            rect=(512, 512, 128, 128),
            cols=1,
            rows=1,
        ),
        VfxTextureSpec(
            key="electric_flash",
            category="electric",
            bundle="effect/prefab/battle/ew085_at_start",
            unity_name="fxpt_0_frash202_a",
            rect=(640, 512, 128, 128),
            cols=1,
            rows=1,
        ),
        VfxTextureSpec(
            key="psychic_ring",
            category="psychic",
            bundle="effect/prefab/battle/ew094_aura",
            unity_name="fxpt_0_ring005_m",
            rect=(768, 512, 128, 128),
            cols=1,
            rows=1,
        ),
        VfxTextureSpec(
            key="shadow_flash",
            category="shadow",
            bundle="effect/prefab/battle/ew247_df_hit",
            unity_name="fxpt_0_flash002_m",
            rect=(896, 512, 128, 128),
            cols=1,
            rows=1,
        ),
        # --- Row 5 (y=640..768): Shadow 16-frame wisp + Water bubbles + Contact slash ---
        VfxTextureSpec(
            key="shadow_wisp",
            category="shadow",
            bundle="effect/prefab/battle/ew247_at_bullet",
            unity_name="fxpt_2_bom201_a",
            rect=(0, 640, 1024, 64),
            cols=16,
            rows=1,
        ),
        VfxTextureSpec(
            key="water_bubble",
            category="water",
            bundle="effect/prefab/battle/ew056_beam",
            unity_name="fxpt_2_bubble002_m_02",
            rect=(0, 704, 512, 64),
            cols=8,
            rows=1,
        ),
        VfxTextureSpec(
            key="contact_slash",
            category="contact",
            bundle="effect_common",
            unity_name="fxpt_2_hit018_m",
            rect=(512, 704, 512, 64),
            cols=4,
            rows=1,
        ),
        # --- Rows 6-7 (y=768..1024): Electric bolt + Psychic wave + Fire mask + Ball/Impact rings ---
        VfxTextureSpec(
            key="electric_bolt",
            category="electric",
            bundle="effect/prefab/battle/ew085_spark01",
            unity_name="fxpt_2_thunder205_a",
            rect=(0, 768, 128, 256),
            cols=2,
            rows=1,
        ),
        VfxTextureSpec(
            key="psychic_wave",
            category="psychic",
            bundle="effect/prefab/battle/ew094_aura",
            unity_name="fxpt_2_line002_m",
            rect=(128, 768, 512, 256),
            cols=8,
            rows=1,
        ),
        VfxTextureSpec(
            key="fire_mask",
            category="fire",
            bundle="effect/prefab/battle/ew053_fire_ran",
            unity_name="fxpt_3_mask001_m",
            rect=(640, 768, 256, 256),
            cols=1,
            rows=1,
        ),
        VfxTextureSpec(
            key="ball_mask",
            category="ball",
            bundle="effect_common",
            unity_name="fxpt_0_mask003_m_02",
            rect=(896, 768, 128, 128),
            cols=1,
            rows=1,
        ),
        VfxTextureSpec(
            key="impact_ring",
            category="contact",
            bundle="effect_common",
            unity_name="fxpt_0_ring001_m",
            rect=(896, 896, 128, 128),
            cols=1,
            rows=1,
        ),
    ]


def validate_layout(specs: list[VfxTextureSpec]) -> None:
    """Assert every tile fits inside 1024x1024 with zero overlap."""
    used: list[tuple[str, int, int, int, int]] = []
    for sp in specs:
        x, y, w, h = sp.rect
        if x < 0 or y < 0 or x + w > ATLAS_WIDTH or y + h > ATLAS_HEIGHT:
            raise ValueError(f"Spec {sp.key} rect {sp.rect} exceeds {ATLAS_WIDTH}x{ATLAS_HEIGHT}")
        for okey, ox, oy, ow, oh in used:
            if not (x + w <= ox or ox + ow <= x or y + h <= oy or oy + oh <= y):
                raise ValueError(f"Atlas overlap between {sp.key} {sp.rect} and {okey} {(ox, oy, ow, oh)}")
        used.append((sp.key, x, y, w, h))


def load_bundle_textures(effects_root: str, specs: list[VfxTextureSpec]) -> dict[str, tuple[Image.Image, str]]:
    """Load required Texture2D objects from RomFS Effects bundles."""
    needed_bundles = sorted({sp.bundle for sp in specs})
    # Always include effect_common as fallback source for shared textures
    if "effect_common" not in needed_bundles:
        needed_bundles.insert(0, "effect_common")

    want_names = {sp.unity_name for sp in specs}
    bundle_textures: dict[tuple[str, str], Image.Image] = {}
    fallback_textures: dict[str, tuple[Image.Image, str]] = {}

    for rel in needed_bundles:
        full_path = os.path.join(effects_root, rel)
        if not os.path.isfile(full_path):
            print(f"[vfx] WARN: missing bundle {full_path}", file=sys.stderr)
            continue
        env = UnityPy.load(full_path)
        for obj in env.objects:
            if obj.type.name != "Texture2D":
                continue
            data = obj.read()
            name = data.m_Name
            if name not in want_names:
                continue
            img = data.image.convert("RGBA")
            bundle_textures[(rel, name)] = img
            if name not in fallback_textures:
                fallback_textures[name] = (img, rel)

    resolved: dict[str, tuple[Image.Image, str]] = {}
    for sp in specs:
        if (sp.bundle, sp.unity_name) in bundle_textures:
            resolved[sp.key] = (bundle_textures[(sp.bundle, sp.unity_name)], sp.bundle)
        elif sp.unity_name in fallback_textures:
            resolved[sp.key] = fallback_textures[sp.unity_name]
        else:
            raise FileNotFoundError(
                f"Required BDSP VFX texture '{sp.unity_name}' (key '{sp.key}') not found in '{sp.bundle}' or effect_common"
            )
    return resolved


def resize_flipbook_clean(src: Image.Image, dst_w: int, dst_h: int, cols: int, rows: int) -> Image.Image:
    """Resize flipbook per-frame so adjacent frames never bleed across cell boundaries."""
    if src.width == dst_w and src.height == dst_h:
        return src.copy()
    if cols <= 1 and rows <= 1:
        return src.resize((dst_w, dst_h), Image.Resampling.LANCZOS)

    out = Image.new("RGBA", (dst_w, dst_h), (0, 0, 0, 0))
    sw = src.width / cols
    sh = src.height / rows
    dw = dst_w // cols
    dh = dst_h // rows
    for r in range(rows):
        for c in range(cols):
            crop = src.crop((int(round(c * sw)), int(round(r * sh)),
                             int(round((c + 1) * sw)), int(round((r + 1) * sh))))
            resized = crop.resize((dw, dh), Image.Resampling.LANCZOS)
            out.paste(resized, (c * dw, r * dh))
    return out


def make_contact_preview(atlas: Image.Image, specs: list[VfxTextureSpec], out_path: str) -> None:
    """Render a labeled 1024x1064 preview of the packed atlas on a dark checker backdrop."""
    header_h = 40
    preview = Image.new("RGB", (ATLAS_WIDTH, ATLAS_HEIGHT + header_h), (14, 18, 28))
    draw = ImageDraw.Draw(preview)

    # Subtle 16x16 dark checkerboard under the atlas region so alpha transparency is obvious
    for y in range(0, ATLAS_HEIGHT, 16):
        for x in range(0, ATLAS_WIDTH, 16):
            c = (22, 26, 38) if ((x // 16 + y // 16) % 2 == 0) else (14, 18, 28)
            draw.rectangle([x, header_h + y, x + 15, header_h + y + 15], fill=c)

    # Composite atlas over backdrop
    bg_rgba = preview.crop((0, header_h, ATLAS_WIDTH, header_h + ATLAS_HEIGHT)).convert("RGBA")
    comp = Image.alpha_composite(bg_rgba, atlas).convert("RGB")
    preview.paste(comp, (0, header_h))

    draw = ImageDraw.Draw(preview)
    draw.rectangle([0, 0, ATLAS_WIDTH - 1, header_h - 1], fill=(18, 24, 38))
    draw.text(
        (12, 12),
        f"BDSP Clean-Room Battle VFX Atlas ({ATLAS_WIDTH}x{ATLAS_HEIGHT} RGBA, {len(specs)} flipbooks/textures)",
        fill=(245, 248, 255),
    )

    cat_colors = {
        "fire": (255, 136, 48),
        "contact": (255, 232, 92),
        "ball": (255, 96, 112),
        "water": (72, 196, 255),
        "ice": (152, 240, 255),
        "electric": (255, 240, 64),
        "psychic": (255, 110, 210),
        "shadow": (176, 130, 255),
    }

    for sp in specs:
        x, y, w, h = sp.rect
        col = cat_colors.get(sp.category, (200, 200, 200))
        draw.rectangle([x, header_h + y, x + w - 1, header_h + y + h - 1], outline=col, width=1)
        # Draw faint dashed cell dividers for flipbook frames
        if sp.cols > 1:
            fw = w // sp.cols
            for c in range(1, sp.cols):
                draw.line([(x + c * fw, header_h + y), (x + c * fw, header_h + y + h - 1)],
                          fill=(col[0] // 2, col[1] // 2, col[2] // 2), width=1)
        label = f"{sp.key} ({sp.cols}x{sp.rows})"
        # Small dark pill behind label text for readability
        tw = min(w - 4, len(label) * 6 + 6)
        draw.rectangle([x + 2, header_h + y + 2, x + 2 + tw, header_h + y + 14], fill=(10, 12, 18))
        draw.text((x + 5, header_h + y + 3), label, fill=col)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    preview.save(out_path)


def extract_vfx_atlas(romfs_cache: str, out_dir: str, contact_sheet: str | None = None) -> dict[str, Any]:
    effects_root = os.path.join(
        romfs_cache, "Data", "StreamingAssets", "AssetAssistant", "Effects"
    )
    if not os.path.isdir(effects_root):
        raise FileNotFoundError(f"Unpacked BDSP RomFS Effects dir not found: {effects_root}")

    specs = build_vfx_specs()
    validate_layout(specs)
    resolved = load_bundle_textures(effects_root, specs)

    atlas = Image.new("RGBA", (ATLAS_WIDTH, ATLAS_HEIGHT), (0, 0, 0, 0))
    entries: dict[str, Any] = {}

    for sp in specs:
        src_img, src_bundle = resolved[sp.key]
        x, y, w, h = sp.rect
        tile = resize_flipbook_clean(src_img, w, h, sp.cols, sp.rows)
        atlas.paste(tile, (x, y))
        entries[sp.key] = {
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "u0": round(x / ATLAS_WIDTH, 6),
            "v0": round(y / ATLAS_HEIGHT, 6),
            "u1": round((x + w) / ATLAS_WIDTH, 6),
            "v1": round((y + h) / ATLAS_HEIGHT, 6),
            "cols": sp.cols,
            "rows": sp.rows,
            "frames": sp.cols * sp.rows,
            "category": sp.category,
            "source_bundle": src_bundle,
            "source_texture": sp.unity_name,
            "native_size": [src_img.width, src_img.height],
        }

    os.makedirs(out_dir, exist_ok=True)
    atlas_path = os.path.join(out_dir, "vfx_atlas.png")
    atlas.save(atlas_path, optimize=True)

    manifest = {
        "schema_version": 1,
        "atlas": "vfx_atlas.png",
        "width": ATLAS_WIDTH,
        "height": ATLAS_HEIGHT,
        "sprites": entries,
    }
    manifest_path = os.path.join(out_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"[vfx] Wrote {atlas_path} ({ATLAS_WIDTH}x{ATLAS_HEIGHT}, {os.path.getsize(atlas_path) // 1024} KB)")
    print(f"[vfx] Wrote {manifest_path} ({len(entries)} textures/flipbooks)")

    if contact_sheet:
        make_contact_preview(atlas, specs, contact_sheet)
        print(f"[vfx] Wrote preview {contact_sheet}")

    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract BDSP battle VFX particle atlas + manifest.json")
    ap.add_argument("--romfs-cache", required=True, help="Unpacked BDSP RomFS root directory")
    ap.add_argument("--out", required=True, help="Output untracked directory (e.g. ~/dz-team/bdsp3d-assets/vfx)")
    ap.add_argument("--contact-sheet", default=None, help="Optional path for labeled visual atlas preview PNG")
    args = ap.parse_args()

    extract_vfx_atlas(
        os.path.expanduser(args.romfs_cache),
        os.path.expanduser(args.out),
        os.path.expanduser(args.contact_sheet) if args.contact_sheet else None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
