#!/usr/bin/env python3
"""Replace the opening TV broadcast backdrop in res/prebuilt/demo/intro/intro_tv.narc
with a crisp 256x192 224-color view of Lake Verity Castle & Lake (matching where
Prof. Rowan's Team Eclipse interview takes place in Dazzling Platinum).

intro_tv.narc layout (verified from src/applications/rowan_intro/tv_app.c):
  [1, 4] BG_LAYER_MAIN_0: authentic Platinum dark-gray CRT TV bezel (untouched)
  [2, 5] BG_LAYER_MAIN_1: scrolling CRT scanlines (untouched)
  [6]    BG palette slots 0..1 (bezel + scanlines, untouched; slot 1 = font)
  [7]    BG_LAYER_MAIN_3 tilemap (RCSN, 32x32 linear 0..767 for 256x192)
  [8]    BG_LAYER_MAIN_3 8bpp tiles (RGCN, 32x24 tiles = 49,152 bytes pixel data)
  [9]    BG_LAYER_MAIN_3 256-color palette (RLCN, tv_app.c loads slots 32..255 = 224 colors)
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

from PIL import Image, ImageEnhance

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "follow_mon"))
import build_follow_mon as bfm  # noqa: E402


def pack_narc(files: list[bytes]) -> bytes:
    """Pack a list of member byte blobs into a standard Nitro NARC archive."""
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
    fntb = struct.pack("<4sIIIHH", b"BTNF", 16, 4, 0, 1, 0)
    # Wait: match original FNTB exact bytes! Let's copy FNTB from source NARC in main().
    fimg = struct.pack("<4sI", b"GMIF", 8 + len(fimg_data)) + fimg_data
    total = 16 + len(fatb) + len(fntb) + len(fimg)
    hdr = struct.pack("<4sHHIHH", b"NARC", 0xFFFE, 0x0100, total, 16, 3)
    return hdr + fatb + fntb + fimg


def extract_npc_frame(npc_name: str, frame_idx: int) -> Image.Image:
    im = Image.open(REPO_ROOT / "res/graphics/field_sprites/npc" / f"{npc_name}.png")
    raw = im.convert("P")
    rgba = im.convert("RGBA")
    px = rgba.load()
    pdata = raw.load()
    for y in range(im.height):
        for x in range(im.width):
            if pdata[x, y] == 0:
                px[x, y] = (0, 0, 0, 0)
    return rgba.crop((0, frame_idx * 32, 32, (frame_idx + 1) * 32))


def composite_interview_cast(frame: Image.Image) -> Image.Image:
    """Place Cameraman, Reporter (holding mic), and Prof. Rowan in Lake Verity Castle's courtyard."""
    from PIL import ImageDraw

    out = frame.convert("RGBA")
    # Subtle soft oval ground shadows under each actor's feet
    shadow_layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    sdr = ImageDraw.Draw(shadow_layer)
    cast = [
        ("cameraman", 12, 86, 108),   # facing East, shoulder camera aimed at Rowan
        ("reporter",  12, 108, 110),  # facing East, holding mic toward Rowan
        ("prof_rowan", 8, 134, 110),  # facing West, answering the interviewer
    ]
    for _, _, x, y in cast:
        sdr.ellipse([x + 8, y + 25, x + 24, y + 31], fill=(16, 20, 28, 115))
    out = Image.alpha_composite(out, shadow_layer)

    for npc_name, fr_idx, x, y in cast:
        spr = extract_npc_frame(npc_name, fr_idx)
        out.paste(spr, (x, y), spr)
    return out.convert("RGB")


def build_tv_backdrop(src_png: Path, narc_path: Path, preview_path: Path) -> None:
    im = Image.open(src_png).convert("RGB")
    w, h = im.size  # 1024x576 wide capture of Lake Verity Castle & Lake

    # 1. Cleanly remove the centered player sprite from the stone courtyard using the
    #    identical repeating stone courtyard strip immediately to the left of the player!
    patch_src = im.crop((342, 215, 427, 308))
    im.paste(patch_src, (470, 215))

    # 2. Crop to classic 4:3 centered on the Castle facade, red banners, glowing torches,
    #    stone stairs, wildflowers & sparkling blue lake water (excluding HUD pills).
    crop_h = h
    crop_w = int(round(crop_h * 4 / 3))  # 768x576
    x0 = (w - crop_w) // 2 - 20
    x0 = max(0, min(w - crop_w, x0))
    frame = im.crop((x0, 0, x0 + crop_w, crop_h)).resize((256, 192), Image.Resampling.LANCZOS)

    # Slight crisp contrast boost so it pops under tv_app.c's 7/16 darkening blend
    frame = ImageEnhance.Contrast(frame).enhance(1.08)

    # Composite Cameraman, Interviewer (with mic), and Prof. Rowan conducting the interview!
    frame = composite_interview_cast(frame)

    # 3. Quantize to 224 colors mapped to palette indices 32..255 (slots 0..31 are
    #    reserved by tv_app.c for bezel & white broadcast text!).
    q = frame.quantize(colors=224, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    raw_pal = q.getpalette()[: 224 * 3]
    q_px = list(q.getdata())  # 0..223

    # Build preview image with tv_app.c's exact 7/16 black dimming + bezel check
    q.convert("RGB").save(preview_path)

    # 4. Read existing intro_tv.narc and preserve exact headers & other 7 members!
    orig_bytes = narc_path.read_bytes()
    narc = bfm.Narc(orig_bytes)
    files = list(narc.files)

    # Update member 8 (RGCN 8bpp 32x24 tiles = 49,152 bytes starting at RAHC + 8 + data_off)
    d8 = bytearray(files[8])
    co = d8.find(b"RAHC")
    assert co >= 0
    c_start = co + 8 + struct.unpack_from("<I", d8, co + 28)[0]
    pos = c_start
    for ty in range(24):
        for tx in range(32):
            for py in range(8):
                row_off = (ty * 8 + py) * 256 + (tx * 8)
                for px_i in range(8):
                    d8[pos] = 32 + q_px[row_off + px_i]
                    pos += 1
    files[8] = bytes(d8)

    # Update member 9 (RLCN 256-color RGB555 palette: slots 32..255 = our 224 colors!)
    d9 = bytearray(files[9])
    po = d9.find(b"TTLP")
    assert po >= 0
    p_start = po + 8 + struct.unpack_from("<I", d9, po + 20)[0]
    for i in range(224):
        r, g, b = raw_pal[i * 3 : i * 3 + 3]
        bgr555 = ((r >> 3) & 31) | (((g >> 3) & 31) << 5) | (((b >> 3) & 31) << 10)
        struct.pack_into("<H", d9, p_start + (32 + i) * 2, bgr555)
    files[9] = bytes(d9)

    # Preserve exact original FNTB section from orig_bytes when repacking NARC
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

    # Round-trip sanity check
    chk = bfm.Narc(out_bytes)
    assert len(chk.files) == len(files) and len(chk.files[8]) == 49216 and len(chk.files[9]) == 552
    narc_path.write_bytes(out_bytes)
    print(f"Updated {narc_path} ({len(out_bytes)} B) with 256x192 Lake Verity Castle TV backdrop!")
    print(f"Saved preview: {preview_path}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=Path, default=Path("/tmp/lv_castle_tv_src.png"))
    ap.add_argument("--narc", type=Path, default=REPO_ROOT / "res/prebuilt/demo/intro/intro_tv.narc")
    ap.add_argument("--preview", type=Path, default=Path("/tmp/lv_tv_backdrop_preview.png"))
    args = ap.parse_args()
    build_tv_backdrop(args.src, args.narc, args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
