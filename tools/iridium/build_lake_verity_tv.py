#!/usr/bin/env python3
"""Build the Lake Verity broadcast from the supplied castle capture.
Interview, reaction and steady shots use members 8/0/10 for Alice and
11/12/13 for Darren. They share palette 9 with slots 0..31 reserved.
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


def composite_cast(frame: Image.Image, mode: str, gender: str) -> Image.Image:
    """mode: 'interview' | 'breaking_exclam' | 'breaking_steady'"""
    out = frame.convert("RGBA")
    shadow_layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    sdr = ImageDraw.Draw(shadow_layer)

    if mode == "interview":
        cast = [
            ("res/graphics/field_sprites/npc/cameraman.png",    12,  74, 108, False),
            ("res/graphics/field_sprites/npc/reporter.png",     12,  98, 110, False),
            ("res/graphics/field_sprites/npc/prof_rowan.png",    8, 126, 110, False),
            (f"res/graphics/field_sprites/player/player_{gender}.png", 8, 148, 110, False),
        ]
    else:
        show_exclam = (mode == "breaking_exclam")
        cast = [
            ("res/graphics/field_sprites/npc/cameraman.png",    12,  74, 108, False),
            ("res/graphics/field_sprites/npc/reporter.png",      8,  98, 110, False),  # faces West directly into the camera!
            ("res/graphics/field_sprites/npc/prof_rowan.png",    0, 126, 110, show_exclam),
            (f"res/graphics/field_sprites/player/player_{gender}.png", 0, 148, 110, show_exclam),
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

    modes = ("interview", "breaking_exclam", "breaking_steady")
    frames = [composite_cast(base, mode, gender) for gender in "fm" for mode in modes]
    pack_broadcast(frames, narc_path, preview_path)


def pack_broadcast(frames, narc_path, preview_path):
    # Keep a single palette so switching poses cannot change the scenery.
    stacked = Image.new("RGB", (256, 192 * len(frames)))
    for i, frame in enumerate(frames):
        stacked.paste(frame, (0, 192 * i))
    q_stack = stacked.quantize(colors=224, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    raw_pal = bytes(q_stack.getpalette()[:224 * 3]).ljust(224 * 3, b"\0")
    all_px = list(q_stack.get_flattened_data())

    orig_bytes = narc_path.read_bytes()
    files = list(bfm.Narc(orig_bytes).files)[:10]
    files.extend([files[0]] * 4)
    prev = Image.new("RGB", (768, 384))
    for i, member in enumerate((8, 0, 10, 11, 12, 13)):
        start = i * 256 * 192
        files[member] = pack_rgcn_8bpp(files[member], all_px[start:start + 256 * 192])
        preview = q_stack.crop((0, 192 * i, 256, 192 * (i + 1)))
        prev.paste(preview.convert("RGB"), (256 * (i % 3), 192 * (i // 3)))
    prev.save(preview_path)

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
    assert len(chk.files) == 14 and all(len(chk.files[i]) == 49216 for i in (8, 0, 10, 11, 12, 13))
    narc_path.write_bytes(out_bytes)
    print(f"Updated {narc_path} with both Lake Verity broadcast casts.")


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
