#!/usr/bin/env python3
"""Build both 256x192 224-color Lake Verity Castle TV broadcast frames inside
res/prebuilt/demo/intro/intro_tv.narc, sharing one joint 224-color palette:

  [8] Interview frame: Cameraman + Reporter (facing East) interviewing Prof. Rowan
      & Ruth/Dawn (facing West) in front of Lake Verity Castle.
  [0] Breaking News reaction frame: Reporter faces South directly toward the TV camera
      while Prof. Rowan & Ruth/Dawn turn North (looking up at the castle) with
      authentic pixel-art [!] exclamation bubbles above their heads!
  [9] Joint 256-color palette (slots 32..255 = 224 colors shared by [8] & [0],
      slots 0..31 preserved for bezel & broadcast text).
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "follow_mon"))
import build_follow_mon as bfm  # noqa: E402


def extract_sprite_frame(rel_path: str, frame_idx: int) -> Image.Image:
    im = Image.open(REPO_ROOT / rel_path)
    raw = im.convert("P")
    rgba = im.convert("RGBA")
    px = rgba.load()
    pdata = raw.load()
    for y in range(im.height):
        for x in range(im.width):
            if pdata[x, y] == 0:
                px[x, y] = (0, 0, 0, 0)
    return rgba.crop((0, frame_idx * 32, 32, (frame_idx + 1) * 32))


def draw_exclamation_bubble(canvas: Image.Image, cx: int, bottom_y: int) -> None:
    """Draw a crisp Platinum-style 13x14 pixel-art [!] exclamation speech bubble."""
    # Authentic Gen 4/5 white rounded speech bubble with dark outline & bold red-black '!'
    art = [
        "   .......   ",
        " ..WWWWWWW.. ",
        ".WWWWW!WWWWW.",
        ".WWWW!!!WWWW.",
        ".WWWW!!!WWWW.",
        ".WWWW!!!WWWW.",
        ".WWWWW!WWWWW.",
        ".WWWWWWWWWWW.",
        ".WWWWW!WWWWW.",
        ".WWWW!!!WWWW.",
        " ..WWWWW..   ",
        "    .W.      ",
        "     .       ",
    ]
    colors = {
        ".": (28, 30, 38, 255),
        "W": (248, 250, 252, 255),
        "!": (232, 48, 48, 255),
    }
    w = len(art[0])
    h = len(art)
    x0 = cx - w // 2
    y0 = bottom_y - h
    px = canvas.load()
    for dy, row in enumerate(art):
        for dx, ch in enumerate(row):
            if ch in colors:
                tx, ty = x0 + dx, y0 + dy
                if 0 <= tx < canvas.width and 0 <= ty < canvas.height:
                    px[tx, ty] = colors[ch]


def composite_cast(frame: Image.Image, mode: str) -> Image.Image:
    """mode: 'interview' | 'breaking_exclam' | 'breaking_steady'"""
    out = frame.convert("RGBA")
    shadow_layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    sdr = ImageDraw.Draw(shadow_layer)

    if mode == "interview":
        cast = [
            ("res/graphics/field_sprites/npc/cameraman.png",    12,  74, 108, False),
            ("res/graphics/field_sprites/npc/reporter.png",     12,  98, 110, False),
            ("res/graphics/field_sprites/npc/prof_rowan.png",    8, 126, 110, False),
            ("res/graphics/field_sprites/player/dp_player_f.png", 8, 148, 110, False),
        ]
    else:
        show_exclam = (mode == "breaking_exclam")
        cast = [
            ("res/graphics/field_sprites/npc/cameraman.png",    12,  74, 108, False),
            ("res/graphics/field_sprites/npc/reporter.png",      8,  98, 110, False),  # faces West directly into the camera!
            ("res/graphics/field_sprites/npc/prof_rowan.png",    0, 126, 110, show_exclam),
            ("res/graphics/field_sprites/player/dp_player_f.png", 0, 148, 110, show_exclam),
        ]

    for _, _, x, y, _ in cast:
        sdr.ellipse([x + 8, y + 25, x + 24, y + 31], fill=(16, 20, 28, 115))
    out = Image.alpha_composite(out, shadow_layer)

    for rel_path, fr_idx, x, y, has_exclam in cast:
        spr = extract_sprite_frame(rel_path, fr_idx)
        out.paste(spr, (x, y), spr)
        if has_exclam:
            draw_exclamation_bubble(out, x + 16, y + 2)
    return out.convert("RGB")


def pack_rgcn_8bpp(template_rgcn: bytes, q_pixels: list[int]) -> bytes:
    buf = bytearray(template_rgcn)
    co = buf.find(b"RAHC")
    assert co >= 0
    c_start = co + 8 + struct.unpack_from("<I", buf, co + 28)[0]
    pos = c_start
    for ty in range(24):
        for tx in range(32):
            for py in range(8):
                row_off = (ty * 8 + py) * 256 + (tx * 8)
                for px_i in range(8):
                    buf[pos] = 32 + q_pixels[row_off + px_i]
                    pos += 1
    return bytes(buf)


def build_tv_backdrops(src_png: Path, narc_path: Path, preview_path: Path) -> None:
    im = Image.open(src_png).convert("RGB")
    w, h = im.size

    # Remove centered player from stone courtyard cleanly
    patch_src = im.crop((342, 215, 427, 308))
    im.paste(patch_src, (470, 215))

    crop_h = h
    crop_w = int(round(crop_h * 4 / 3))
    x0 = max(0, min(w - crop_w, (w - crop_w) // 2 - 20))
    base = im.crop((x0, 0, x0 + crop_w, crop_h)).resize((256, 192), Image.Resampling.LANCZOS)
    base = ImageEnhance.Contrast(base).enhance(1.08)

    frame_interview = composite_cast(base, "interview")
    frame_breaking_exclam = composite_cast(base, "breaking_exclam")
    frame_breaking_steady = composite_cast(base, "breaking_steady")

    # Jointly quantize all three 256x192 frames onto ONE shared 224-color palette!
    stacked = Image.new("RGB", (256, 576))
    stacked.paste(frame_interview, (0, 0))
    stacked.paste(frame_breaking_exclam, (0, 192))
    stacked.paste(frame_breaking_steady, (0, 384))
    q_stack = stacked.quantize(colors=224, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    raw_pal = q_stack.getpalette()[: 224 * 3]
    all_px = list(q_stack.get_flattened_data())
    px_interview = all_px[: 256 * 192]
    px_breaking_exclam = all_px[256 * 192 : 256 * 384]
    px_breaking_steady = all_px[256 * 384 :]

    # Save side-by-side preview of all three frames
    prev = Image.new("RGB", (768, 192))
    q_rgb = q_stack.convert("RGB")
    prev.paste(q_rgb.crop((0, 0, 256, 192)), (0, 0))
    prev.paste(q_rgb.crop((0, 192, 256, 384)), (256, 0))
    prev.paste(q_rgb.crop((0, 384, 256, 576)), (512, 0))
    prev.save(preview_path)

    orig_bytes = narc_path.read_bytes()
    narc = bfm.Narc(orig_bytes)
    files = list(narc.files)[:10]  # idempotent on re-runs!

    # Member 8 = Interview, Member 0 = Breaking News + [!], Member 10 = Breaking News steady (no [!])
    files[8] = pack_rgcn_8bpp(files[8], px_interview)
    files[0] = pack_rgcn_8bpp(files[0], px_breaking_exclam)
    files.append(pack_rgcn_8bpp(files[0], px_breaking_steady))

    # Member 9 = Shared 256-color palette (slots 32..255)
    d9 = bytearray(files[9])
    po = d9.find(b"TTLP")
    assert po >= 0
    p_start = po + 8 + struct.unpack_from("<I", d9, po + 20)[0]
    for i in range(224):
        r, g, b = raw_pal[i * 3 : i * 3 + 3]
        bgr555 = ((r >> 3) & 31) | (((g >> 3) & 31) << 5) | (((b >> 3) & 31) << 10)
        struct.pack_into("<H", d9, p_start + (32 + i) * 2, bgr555)
    files[9] = bytes(d9)

    # Repack NARC preserving exact original FNTB section
    fntb_off = orig_bytes.find(b"BTNF")
    fntb_sz = struct.unpack_from("<I", orig_bytes, fntb_off + 4)[0]
    orig_fntb = orig_bytes[fntb_off : fntb_off + fntb_sz]

    fatb_entries = bytearray()
    fimg_data = bytearray()
    for blob in files:
        start = len(fimg_data)
        fimg_data.extend(blob)
        end = len(fimg_data)
        while len(fimg_data) % 4 != 0:
            fimg_data.append(0xFF)
        fatb_entries.extend(struct.pack("<II", start, end))

    fatb = struct.pack("<4sII", b"BTAF", 12 + len(fatb_entries), len(files)) + fatb_entries
    fimg = struct.pack("<4sI", b"GMIF", 8 + len(fimg_data)) + fimg_data
    total = 16 + len(fatb) + len(orig_fntb) + len(fimg)
    hdr = struct.pack("<4sHHIHH", b"NARC", 0xFFFE, 0x0100, total, 16, 3)
    out_bytes = hdr + fatb + orig_fntb + fimg

    chk = bfm.Narc(out_bytes)
    assert len(chk.files) == 11 and len(chk.files[0]) == 49216 and len(chk.files[8]) == 49216 and len(chk.files[10]) == 49216
    narc_path.write_bytes(out_bytes)
    print(f"Updated {narc_path} ({len(out_bytes)} B) with Interview [8] + Breaking [!] [0] + Breaking Steady [10]!")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=Path, default=Path("/tmp/lv_castle_tv_src.png"))
    ap.add_argument("--narc", type=Path, default=REPO_ROOT / "res/prebuilt/demo/intro/intro_tv.narc")
    ap.add_argument("--preview", type=Path, default=Path("/tmp/lv_tv_2frames_preview.png"))
    args = ap.parse_args()
    build_tv_backdrops(args.src, args.narc, args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
