"""Indexed pixel textures for the forest. Each ground tile spans 16 texels."""

from pathlib import Path

import nsbtx
import numpy as np
from PIL import Image

BY_NAME = Path(__file__).resolve().parents[2] / "tools/texpack/demo/TexturePack/by_name"


def _load_quantized(name, size, pal_hex, cutout=False, lo=1, hi=10):
    """Load authentic hand-pixelated Gen 5 / Iridium pixel art and remap luminance cleanly into a 16-color palette."""
    im = Image.open(BY_NAME / name).convert("RGBA")
    if im.size != size:
        im = im.resize(size, Image.Resampling.NEAREST)
    arr = np.asarray(im, dtype=float)
    alpha = arr[:, :, 3]
    lum = arr[:, :, 0] * 0.299 + arr[:, :, 1] * 0.587 + arr[:, :, 2] * 0.114
    vis = alpha >= 128 if cutout else np.ones(lum.shape, dtype=bool)
    vmin, vmax = float(lum[vis].min()), float(lum[vis].max())
    t = np.clip((lum - vmin) / max(1.0, vmax - vmin), 0.0, 1.0)
    idx = np.round(lo + t * (hi - lo)).astype(int)
    if cutout:
        idx = np.where(vis, idx, 0)
    pal = [tuple(bytes.fromhex(c)) for c in pal_hex.split()]
    assert len(pal) == 16
    return idx, pal


def textures():
    rng = np.random.RandomState(111)
    y, x = np.mgrid[:64, :64]

    def noise(size):
        # Smooth periodic value noise, with integer texel coordinates.
        a = rng.uniform(-1, 1, (64 // size,) * 2)
        i, j = y // size, x // size
        u, v = (x % size) / size, (y % size) / size
        n = len(a)
        return (a[i, j] * (1 - u) + a[i, (j + 1) % n] * u) * (1 - v) + (
            a[(i + 1) % n, j] * (1 - u) + a[(i + 1) % n, (j + 1) % n] * u
        ) * v

    def pixels(data, colors):
        pal = [tuple(bytes.fromhex(c)) for c in colors.split()]
        assert len(pal) == 16
        return data.astype(int), pal

    # Warmer, sunlit rich emerald woodland meadow turf matched to Iridium Terrace Woods (#129240..#26b952)
    leaf = (
        "063318 09491f 0d6128 117931 15903b 1aa444 21b54d 2ec458 "
        "40d166 57dd78 73e88d 93f1a6 b4f8c1 d4fce0 ebffef f6fff8"
    )
    dapple = noise(16) * 0.70 + noise(8) * 0.85 + noise(4) * 0.55 + noise(2) * 0.35
    grass = np.clip(5.6 + dapple, 4, 7).astype(int)
    for _ in range(110):
        j, i = rng.randint(2, 61, 2)
        grass[i, j : j + 2] = np.clip(grass[i, j : j + 2] - 1, 4, 7)
        grass[i - 1, j - 1 : j + 1] = np.clip(grass[i - 1, j - 1 : j + 1] + 1, 4, 7)
    out = {"ef_sod": pixels(grass, leaf)}

    # LUSH SCALLOPED GEN 5 TALL GRASS (balanced emerald-shadow base #128836 + crisp bright yellow-green inner star glints!)
    fern = (
        "128836 094513 105c19 1b7822 2a942b 3eb034 56c83e 72dc52 "
        "90ea6c acf488 c6f9a6 dcfbc2 edfdd9 f7ffed fbfff8 fffffe"
    )
    kusa_base, fern_pal = _load_quantized("c1_kusa_ec2.png", (16, 16), fern, cutout=True, lo=1, hi=5)
    kusa_tips, _ = _load_quantized("c1_kusa_ec1.png", (16, 16), fern, cutout=True, lo=3, hi=7)
    out["ef_brush"] = (kusa_base, fern_pal)
    out["ef_tips"] = (kusa_tips, fern_pal)

    # AUTHENTIC GAME FREAK GEN 5 CRISP HAND-PIXELED TREE CANOPIES (g5_54ki02bx.png + g5_54ki02dx.png!)
    # Native crisp 64x64 pixel-art leaf clusters quantized to deep saturated woodland emerald (ZERO blurry blobs, ZERO pale yellow washout!)
    crown = (
        "0d3614 14491b 1c5e23 26752b 328c34 40a23d 50b648 64c657 "
        "7cd56c 96e383 b0ef9e c9f6b9 dffbd4 edfde7 f7fef3 fffffc"
    )
    tree_lower, crown_pal = _load_quantized("g5_54ki02bx.png", (64, 64), crown, cutout=True, lo=1, hi=6)
    tree_mid, _ = _load_quantized("g5_54ki02dx.png", (64, 64), crown, cutout=True, lo=2, hi=7)
    # Deeply shaded oak base, rich mid emerald crown, and sunlit emerald top — all crisp hand-pixeled Gen 5 art!
    out["ef_oak"] = (np.where(tree_lower == 0, 0, np.clip(tree_lower - 1, 1, 5)), crown_pal)
    out["ef_crown"] = (tree_lower, crown_pal)
    out["ef_sun"] = (tree_mid, crown_pal)
    u, v = (x - 31.5) / 31, (y - 31.5) / 30
    radius = np.hypot(u, v)
    shadow = radius + noise(4) * 0.06
    # Rich soft dark-emerald ambient-occlusion contact shadow (clearly grounds stumps, boulders, hollow log & cliff bases!)
    out["ef_root"] = pixels(np.where(shadow < 1, np.clip(0.9 + shadow * 1.9 + noise(4) * 0.25, 1, 3), 0), leaf)
    # DEEPER, COOLER WALNUT-UMBER CLIFF ROCK PALETTE (contrasts crisply against warm wooden stairs & sienna boulders!)
    soil = (
        "1a130b 2a1f13 3c2d1c 4f3c26 624c32 755d3f 886f4e 9b8260 "
        "ae9674 c0aa89 d1bea0 0a451c 106028 177d34 1f9842 29b04e"
    )
    soil_pal = [tuple(bytes.fromhex(c)) for c in soil.split()]
    y64, x256 = np.mgrid[:64, :256]
    def noise256(cell):
        grid = rng.uniform(-1, 1, (64 // cell, 256 // cell))
        row, col = y64 // cell, x256 // cell
        fy = (y64 % cell) / cell
        fx = (x256 % cell) / cell
        fy = fy * fy * (3 - 2 * fy)
        fx = fx * fx * (3 - 2 * fx)
        r1 = (row + 1) % grid.shape[0]
        c1 = (col + 1) % grid.shape[1]
        a = grid[row, col] * (1 - fx) + grid[row, c1] * fx
        b = grid[r1, col] * (1 - fx) + grid[r1, c1] * fx
        return a * (1 - fy) + b * fy

    n64, n32, n16, n8, n4 = noise256(64), noise256(32), noise256(16), noise256(8), noise256(4)
    col_striate = (
        np.mean(n16, axis=0, keepdims=True) * 1.15
        + np.mean(n8, axis=0, keepdims=True) * 1.30
        + np.mean(n4, axis=0, keepdims=True) * 0.75
    )
    fine_grain = n32 * 0.45 + n16 * 0.60 + n8 * 0.55 + n4 * 0.40
    cliff_256 = np.clip(4.6 + col_striate + fine_grain - (y64 / 64.0) * 1.10, 2, 8).astype(int)
    crevice = (np.mean(n8, axis=0, keepdims=True) + n4 * 0.35) < -0.52
    cliff_256 = np.where(crevice, 1, cliff_256)
    # Sculpted organic dark-walnut rocky footing stones along bottom 12 rows (faceted stones, NOT flat bar or bricks!)
    stone_top = 52 + (n32 * 2.6 + n16 * 2.2 + n8 * 1.4).astype(int)
    stone_val = np.clip(3.2 + n16 * 1.3 + n8 * 0.9 - (y64 - 52) * 0.10, 1, 5).astype(int)
    cliff_256 = np.where(y64 >= stone_top, stone_val, cliff_256)
    # Deeply scalloped organic emerald grass overhang brow across top 6..12 rows
    edge_256 = (8.5 + n64 * 2.8 + n32 * 2.4 + n16 * 1.6 + n8 * 1.0).astype(int)
    cliff_256 = np.where(y64 < edge_256, np.clip(14.5 - y64 * 0.35, 11, 15).astype(int), cliff_256)
    cliff_256 = np.where((y64 >= edge_256) & (y64 <= edge_256 + 1), 1, cliff_256)
    out["ef_cliff"] = (cliff_256, soil_pal)
    out["ef_bark"] = pixels(np.clip(4.0 + 1.8 * np.sin(0.79 * x + noise(8)) + noise(4) + noise(2), 1, 7), soil)
    trunk = np.where(x % 8 < 2, 1, 4.8 + y / 34 - x % 4 * 0.45)
    out["ef_trunk"] = pixels(trunk[::4, :16], soil)
    rough = noise(4) * 0.08 + noise(2) * 0.035
    edge_64 = edge_256[:, :64]
    turf = np.where(y < edge_64 + 4, np.clip(3.4 + y / 3.2 + rough * 7, 1, 6), 0)
    out["ef_turf"] = pixels(turf[:16:2, ::2], leaf)
    # DEEPER EARTHY REDDISH-UMBER CRAGGY BOULDERS (#8A5B3E / #6E442C — NO bright orange-tan!)
    boulder_pal = (
        "1b0f08 2c180e 402416 563320 6e442c 84563a 99694a ad7d5d "
        "bf9272 d0a88a dfbda3 ecd1bc f5e3d4 faf0e8 fdf7f3 fffffc"
    )
    top_light = (1.0 - y / 63.0) * 2.9 + np.where(x < 22, 1.5, np.where(x < 43, -0.1, -2.1))
    rock_pat = noise(16) * 0.65 + noise(8) * 0.85 + noise(4) * 0.65 + noise(2) * 0.35
    rock_val = np.clip(3.2 + top_light + rock_pat, 1, 7)
    rock_val = np.where((y < 2) | (y > 59) | (x < 2) | (x > 61), 1, rock_val)
    out["ef_stone"] = pixels(rock_val[::2, ::2], boulder_pal)
    plank_pal = (
        "2d1e10 422c18 54391f 664627 785430 89633a 9a7346 aa8354 "
        "b99365 c7a477 d5b68b e1c8a1 ecd9b8 f5e8d0 fbf3e4 fffff8"
    )
    out["ef_plank"] = pixels(
        np.where(x % 8 == 0, 1, np.where(x % 8 == 1, 8, 5.4 + noise(4) + noise(2) + x % 8 * 0.18)), plank_pal
    )
    # RICH MOSSY OLIVE-SAGE FLUTED HEX STUMP BARK (#95AE74 hi / #6F8B56 mid / #486036 deep grooves — ZERO blank concrete, ZERO corrugated stripes!)
    stump_bark_pal = (
        "1c2b14 2c4020 3d552d 4e6839 607c47 728f57 84a167 96b277 "
        "a7c38a b9d39d 7d6530 94793c ab8e49 c1a45a d6bb6f ebd388"
    )
    taper = 1.0 - (y / 63.0) * 0.14
    v_col = np.mean(noise(16), axis=0, keepdims=True) * 0.65 + np.mean(noise(8), axis=0, keepdims=True) * 0.50
    flutes = (
        np.sin(x * 0.90 + noise(16) * 0.90) * 0.56
        + np.sin(x * 2.0 + 0.4) * 0.24
        + v_col * 0.85
    ) * taper + noise(8) * 0.22
    band_shade = np.where(x < 22, 1.30, np.where(x < 43, 0.0, -1.55))
    # Crisp 3-texel dark under-rim overhang shadow + grounded mossy base AO!
    lip_ao = np.where(y < 8, -2.8 * (1.0 - y / 8.0), 0.0)
    base_ao = np.where(y > 54, -2.2 * ((y - 54) / 9.0), 0.0)
    bark_val = np.clip(5.1 + band_shade + flutes + lip_ao + base_ao, 1, 8)
    bark_val = np.where(y < 2, 1, bark_val)
    out["ef_log"] = pixels(bark_val, stump_bark_pal)
    # RICH 5-BAND CONCENTRIC WOOD RINGS (dark umber heartwood #4c3a18 -> warm golden-olive sapwood #a08a44 -> crisp dark bark outline!)
    stump_top_pal = (
        "2d220c 3f3012 52401a 665123 7b642e 8f783b a28c49 b49f5a "
        "c4b16e d3c283 e0d299 ece1b2 3c5429 527138 6b8d4a 85a861"
    )
    bayer = (((x & 1) ^ (y & 1)) - 0.5) * 0.22
    warp_r = radius + noise(16) * 0.09 + noise(8) * 0.045 + noise(4) * 0.02
    sun_grad = -(u * 0.48 + v * 0.38)
    # Full-surface 5-band concentric rings radiating from rich dark heartwood core to sunlit golden-olive sapwood!
    rings = 3.0 + (radius ** 0.85) * 3.8 + np.sin(26 * warp_r) * 0.72 + sun_grad * 0.65 + bayer + noise(4) * 0.12
    out["ef_rings"] = pixels(
        np.where(radius > 0.94, 1, np.where(radius > 0.90, 2, np.clip(rings, 2, 8))),
        stump_top_pal,
    )
    # Deep recessed dark cavity for hollow fallen log interior (index 1..2 soil!)
    out["ef_dark"] = pixels(np.clip(1.0 + radius**2.0 * 1.8 + noise(4) * 0.25, 1, 2), soil)
    # WARM MUTED EARTHY BEIGE-TAUPE MUSHROOMS with dark umber outlines (ZERO cold bright silver-white!)
    mush_pal = (
        "382e24 4b3f32 615344 776857 8d7d6a a1917d b4a591 c5b7a5 "
        "d4c8b8 e1d7ca ede5db f6f1ea b48a5c cca272 e2ba8a f4d4a6"
    )
    mush_grad = np.clip(7.6 - y * 0.09 + dapple * 0.35, 2, 8)
    mush_grad = np.where((y > 56) | (y < 3), 1, mush_grad)
    out["ef_fungus"] = pixels(mush_grad[::4, ::4], mush_pal)
    cap_grad = np.clip(7.4 - radius * 2.4 + dapple * 0.28, 3, 8)
    out["ef_cap"] = pixels(np.where(radius > 0.90, 1, np.where(radius > 0.84, 2, cap_grad)), mush_pal)
    # Rich silky cerulean-sapphire mountain river matched to Iridium Terrace Woods (#026694..#1fa0d1)
    river = (
        "023b56 034f72 04628c 0672a3 0980b5 0e8ec4 189dd1 29addb "
        "44bee3 64cee9 86dde9 a8eae9 c8f4f4 e0f9fa f0fdff ffffff"
    )
    # Luminous mint-seafoam turquoise waterfall curtain with crisp sparkling white side columns & 2-tone bubbly foam!
    cascade = (
        "0c6278 197886 2a8e93 3ca09d 4db0a8 5ec0b7 71cec5 87dbd2 "
        "9fe6dd b7efe6 cff6ee e0faf3 edfdf8 f5fffc fbfffe ffffff"
    )
    animations = {}

    def animate(name, ticks, frames, colors=river):
        # Use the first frame on load. Subsequent transfers replace only texels.
        frames = np.asarray(frames, dtype=int)
        # Check after palette quantization. Only permanently transparent
        # texels may stay constant across a complete loop.
        visible = frames.max(axis=0) > 0 if name in CUTOUT else True
        assert not np.any(visible & (np.ptp(frames, axis=0) == 0)), name
        out[name] = pixels(frames[0], colors)
        animations[name] = ticks, frames

    # Silky cerulean-sapphire layered river ripples (NO noisy white speckle blotches!)
    tau = 2 * np.pi
    swell = tau * y / 32 + noise(16) * 2.8 + noise(8) * 1.4
    crest = tau * 4 * y / 64 + noise(8) * 2.2 + noise(4) * 0.65
    fleck, sheen = noise(4), noise(2)
    stream = []
    for i in range(16):
        t = tau * i / 16
        wave = np.sin(swell - t)
        ripple = np.cos(crest - 2 * t + wave * 0.5)
        glint = fleck * np.cos(t) + sheen * np.sin(t)
        light = np.maximum(0, ripple * 0.72 + glint * 0.65 - 0.85)
        stream.append(np.clip(5.1 + wave * 1.05 + ripple * 0.55 + light * 2.4 + glint * 0.28, 2, 9))
    animate("ef_stream", 3, stream)

    # Delicate soft aqua+white water ripple collar around river stumps & bridge pilings (NO stark flat white ring!)
    ring = radius + noise(4) * 0.030
    ripples = []
    for i in range(12):
        phase = tau * (ring * 2.6 - i / 12)
        wobble = 0.028 * np.sin(tau * (np.arctan2(v, u) * 3 / tau + i / 12)) + 0.016 * np.cos(phase)
        shimmer = 1.6 * np.sin(phase)
        band = (ring >= 0.64 + wobble) & (ring <= 0.80 + wobble)
        val = np.where(band, np.clip(13.2 + shimmer - np.abs(ring - 0.71) * 24.0, 9, 15), 0)
        ripples.append(val)
    animate("ef_ripple", 4, ripples)

    # Soft feathered translucent turquoise-to-cerulean plunge pool (ZERO hard solid disc edge!)
    # CRISP PIXEL-ART 2-BAND CONCENTRIC TURQUOISE PLUNGE-POOL RIPPLE ARCS (NO blurry airbrushed glow — matches Terrace Woods!)
    churn = noise(4) + noise(2)
    distance = np.hypot(u * 0.78, y / 64) + churn * 0.008
    pool = []
    for i in range(16):
        front = np.cos(tau * (distance * 1.15 - i / 16))
        edge = 0.93 + front * 0.028
        # Crisp 2-step pixel-art concentric aqua arcs: bright inner foam-aqua core -> crisp darker-aqua outer ripple ring!
        band = np.where(distance < edge * 0.62, 7.6 + front * 1.1, np.where(distance < edge * 0.86, 5.2 + front * 1.0, 3.2 + front * 0.9))
        band += np.roll(churn, 4 * i, axis=0) * 0.35
        pool.append(np.where(distance < edge, np.clip(np.round(band), 2, 9), 0))
    animate("ef_eddy", 2, pool, cascade)

    # CRISP VERTICAL FALLING SEAFOAM CURTAIN WITH STRAIGHT VERTICAL WHITE FOAM SIDE STREAMS (ZERO horizontal wave banding!)
    coarse = noise(16)
    streaks = rng.uniform(-1, 1, (8, 32))
    fraction = y % 8 / 8
    strands = streaks[y // 8, x // 2] * (1 - fraction) + streaks[(y // 8 + 1) % 8, x // 2] * fraction
    v_lanes = np.sin(x * 0.58) * 0.80 + np.sin(x * 1.32 + 0.6) * 0.45
    margin = np.minimum(x, 63 - x)
    curve_y = 6.0 + 3.0 * ((x - 31.5) / 31.5) ** 2
    crest = np.clip(1 - np.abs(y - curve_y) / 4.5, 0, 1)
    mist = np.clip((y - 52) / 11, 0, 1)
    falls = []
    for i in range(16):
        flow = np.roll(strands * 0.55 + coarse * 0.35, i * 4, axis=0)
        # Straighter, cleaner translucent mint-aqua vertical curtain (reduced lateral sway!)
        shimmer_v = np.sin(y * 0.22 - i * tau / 16 + x * 0.14) * 1.10
        top_boost = np.where(y < 14, 1.0, 0.0)
        rim_w = 3.5 + top_boost + np.sin(y * 0.30 - i * tau / 16) * 0.50
        rim = np.clip((rim_w - margin) / 0.90, 0, 1)
        sheet = 6.3 + v_lanes * 0.55 + flow + shimmer_v + crest * 1.6 + mist * 1.5
        sheet -= np.maximum(0, curve_y - y) * 0.14
        falls.append(np.clip(sheet * (1 - rim) + (12.4 + flow * 0.8 + shimmer_v * 1.6) * rim, 1, 15))
    animate("ef_falls", 1, falls, cascade)

    # Cleaned billowing Gen 5 waterfall splash foam (zero top 3 rows -> ZERO stray floating single-pixel white dots!)
    shibu_base, _ = _load_quantized("c2_taki_shibu_1.png", (16, 16), cascade, cutout=True, lo=8, hi=14)
    shibu_base[:3, :] = 0
    shibu_64 = np.tile(shibu_base, (1, 4))
    foam = []
    for i in range(16):
        shifted = np.roll(shibu_64, i * 2, axis=1)
        pulse = np.round(np.sin(x[:16] * 0.40 + i * tau / 16) * 1.4).astype(int)
        # Organic scalloped billowing wave across bottom rows (y=12..15) so foam never ends on a straight ruler bar!
        bot_cut = 12.2 + 2.4 * np.abs(np.sin(x[:16] * np.pi / 9.0 - i * tau / 16))
        side_taper = (x[:16] < 2) | (x[:16] > 61)
        frame = np.where((shifted == 0) | (y[:16] > bot_cut) | (side_taper & (y[:16] < 5)), 0, np.clip(shifted + pulse, 8, 15))
        foam.append(frame)
    animate("ef_foam", 1, foam, cascade)

    # Deep royal-blue shoreline depth-shadow contour hugging all riverbanks seamlessly (recesses water under banks!)
    rim = 11.5 + np.sin(tau * x / 64.0) * 1.0
    bank = []
    for i in range(12):
        wave = np.sin(tau * (x / 64.0 - i / 12.0))
        shore = np.where(y < rim + wave * 1.3, np.clip(1.3 + y / 8.5 + wave * 0.90, 1, 3), 0)
        bank.append(shore[:16, ::2])
    animate("ef_bank", 3, bank)

    # Crisp, bold 5-blade dark-olive woodland grass tufts matching /tmp/iridium_terrace_crop.png bottom-right!
    flecks = np.array([[int(c, 16) for c in line] for line in (
        "0000000000000000",
        "0000000000000000",
        "0000000f00000000",
        "000f000e000f0000",
        "000e00ed000e0000",
        "0f0dd0dc00dd0f00",
        "0e0cc0cc00cc0e00",
        "00dccccccccd0000",
        "000cccccccc00000",
        "0000cccccc000000",
        "0000000000000000",
        "0000000000000000",
        "0000000000000000",
        "0000000000000000",
        "0000000000000000",
        "0000000000000000",
    )])
    out["ef_leaf"] = pixels(flecks, stump_top_pal)
    return out, animations


CUTOUT = {"ef_turf", "ef_bank", "ef_ripple", "ef_eddy", "ef_oak", "ef_crown", "ef_sun", "ef_tips", "ef_root", "ef_foam", "ef_leaf"}


def texels(img):
    assert img.min() >= 0 and img.max() < 16
    return (img[:, ::2] | img[:, 1::2] << 4).astype("uint8").tobytes()


def pack():
    textures_out, palettes, defs = [], [], []
    images, animations = textures()
    packed = {}
    for name, (img, pal) in images.items():
        h, w = img.shape
        texture = dict(name=name, fmt=3, w=w, h=h, c0=int(name in CUTOUT), data=texels(img))
        textures_out.append(texture)
        if name in animations:
            ticks, frames = animations[name]
            sequence = [dict(texture, name=f"{name}.{i}", data=texels(f)) for i, f in enumerate(frames)]
            blob = nsbtx.build(sequence, [])
            decoded = nsbtx.parse(blob)["textures"]
            assert decoded[0]["data"] == texture["data"]
            assert len({t["data"] for t in decoded}) == len(frames)
            packed[name] = len(frames), ticks, blob
        palettes.append({"name": name, "colors": [nsbtx.bgr555(c) for c in pal], "pltt4": 0})
        defs.append(
            {
                "name": name,
                "texture": name,
                "palette": name,
                "size": [w, h],
                "repeat": [True, True],
                "polygon_attr": {
                    "lights": 0 if name in ("ef_falls", "ef_foam", "ef_eddy") else 1,
                    "cull": "none" if name in CUTOUT else "back",
                    "fog": True,
                },
            }
        )
    blob = nsbtx.build(textures_out, palettes)
    decoded = nsbtx.parse(blob)
    assert sum(nsbtx.vram_usage(decoded)) <= 128 * 1024
    for a, b in zip(decoded["textures"], textures_out, strict=True):
        assert (a["name"], a["data"], a["c0"]) == (b["name"], b["data"], b["c0"])
    return blob, defs, packed
