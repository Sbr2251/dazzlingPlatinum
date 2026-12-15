"""Route 218 pixel art & animated field textures. Indexed colours, Gen 5 mined assets + crisp pixel art."""
from pathlib import Path

import numpy as np
from PIL import Image

BY_NAME = Path(__file__).resolve().parents[2] / "tools/texpack/demo/TexturePack/by_name"
TAU = 2.0 * np.pi


def palette(hexes):
    if isinstance(hexes, str):
        pal = [tuple(bytes.fromhex(c)) for c in hexes.split()]
    else:
        pal = [tuple(c) for c in hexes]
    assert len(pal) == 16
    return pal


def load_quantized(name, size, pal_spec, cutout=False, lo=1, hi=10):
    """Load authentic hand-pixeled Gen 5 / Iridium pixel art and remap luminance cleanly into a 16-color palette."""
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
    return idx, palette(pal_spec)


def _periodic_noise(h, w, cell, rng):
    """Smooth periodic value noise over (h, w) with lattice cell size `cell`."""
    gh, gw = max(1, h // cell), max(1, w // cell)
    grid = rng.uniform(-1.0, 1.0, (gh, gw))
    y, x = np.mgrid[:h, :w]
    row, col = (y // cell) % gh, (x // cell) % gw
    fy = (y % cell) / float(cell)
    fx = (x % cell) / float(cell)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)
    r1, c1 = (row + 1) % gh, (col + 1) % gw
    a = grid[row, col] * (1.0 - fx) + grid[row, c1] * fx
    b = grid[r1, col] * (1.0 - fx) + grid[r1, c1] * fx
    return a * (1.0 - fy) + b * fy


# Moonlit-aqua Everspring waterfall & plunge-pool cascade palette (index 0 transparent on cutout textures).
CASCADE_HEX = (
    "244684 2e5ea2 3878bc 4696ce 58b4dc 72cce6 92e0f0 b4eefa "
    "d2f6fe e8fbff f6feff ffffff 6678c4 8a9ce0 b6c4f4 e0e6ff"
)

# Shimmering moonlit shoreline/piling water foam ring palette (index 0 transparent).
RIPPLE_HEX = (
    "000000 325c98 4076b4 5292cc 68aedc 82c8ea 9edcf4 bcebfa "
    "d8f6fe ecfeff f8ffff ffffff 7c8ad4 9ea8e8 c2c8f8 e6eaff"
)

# Neutral luminous white / pearl flame & wisp palette so vertex colours tint cleanly into
# warm amber-gold (road lanterns), cyan-lavender (sanctuary lanterns / Rift Conduit), or rose-magenta (fairy wisps).
FLAME_HEX = (
    "000000 585860 6c6c74 808088 94949c a8a8b0 b8b8c0 c8c8d0 "
    "d6d6de e2e2ea ececf4 f4f4fa fafaff fcfcff fefeff ffffff"
)


def rose_window():
    """Moonstone pavement around the fountain. Spans the 15x15 octagon cleanly at 16 px/tile."""
    y, x = np.mgrid[-128:128, -128:128] + 0.5
    r = np.hypot(x, y)
    a = np.arctan2(y, x)
    octagon = np.maximum.reduce([np.abs(x), np.abs(y), (np.abs(x) + np.abs(y)) / np.sqrt(2.0)])
    rng = np.random.RandomState(218)
    # Staggered moonstone-lilac flagstones outside the rose, radial cut glass inside.
    u = (x + 8 * (y // 8 % 2)) % 16
    v = y % 8
    field = rng.randint(0, 3, (32, 17))[
        (y.astype(int) + 128) // 8,
        ((x + 128 + 8 * (y // 8 % 2)) // 16).astype(int),
    ]
    img = 7 + field
    img[(v < 1) | (u < 1)] = 6
    img[(v > 7) | (u > 15)] = 10
    img[octagon < 106] = np.where(octagon[octagon < 106] < 102, 8, 3)
    img[(octagon > 102) & (octagon < 104)] = 12
    img[r < 95] = 2
    img[r < 92] = 12
    img[r < 90] = 4
    img[r < 80] = 1
    img[r < 78] = 11
    img[r < 76] = 3
    for phase, length, width, dark, light in [(np.pi / 8, 73, 14, 13, 14), (0, 75, 19, 5, 15)]:
        theta = (a - phase + np.pi / 8) % (np.pi / 4) - np.pi / 8
        d = r * np.cos(theta)
        # Pointed petals with gold bezels and a bright vein.
        f = np.abs(r * np.sin(theta)) / width + ((d - 42) / (length - 42)) ** 2
        img[f < 1.05] = 1
        img[f < 0.96] = 12
        img[f < 0.85] = np.where(theta[f < 0.85] < 0, light, dark)
        img[(f < 0.62) & (np.abs(theta) < 0.018)] = 10
    for n in range(32):
        angle = n * np.pi / 16
        dx, dy = np.abs(x - 85 * np.cos(angle)), np.abs(y - 85 * np.sin(angle))
        star = np.sqrt(dx) + np.sqrt(dy)
        img[star < (2.85 if n % 2 == 0 else 1.85)] = 12 if n % 4 else 14
        img[star < 1.65] = 10
    img[octagon < 26] = 11
    img[octagon < 24] = 2
    img[octagon < 22] = 0
    return img, palette(
        "261d46 392f64 524382 6a569a 8d78b4 549eb4 9888b4 b6a5ce c4b5d8 d2c4e2 "
        "fff7de ba6e66 fbc478 ca5c94 f89fc4 8adcd6"
    )


def crown(lilac):
    """Authentic hand-pixeled Gen 5 canopy (g5_54ki02bx + g5_54ki02dx) quantized to sakura-rose / twilight-wisteria.
    Rich saturated blossom boughs with dark-violet shaded lower tiers and crisp floret highlights (NO bleached spotlight!)."""
    if lilac:
        # Twilight-wisteria: deep indigo-violet shaded lower tiers -> rich saturated wisteria -> soft pastel lilac (no white blowout!)
        pal_hex = (
            "000000 2b1c4a 3e2a6a 523a8a 684ca8 7f62c2 967ad8 ac92e8 "
            "bfa8f2 d2c0f8 e2d4fc eee4ff 483670 745eae c8b4f4 f2e4d8"
        )
    else:
        # Sakura-rose: deep plum-violet shaded lower tiers -> lush cherry-blossom pink -> soft warm rose highlights
        pal_hex = (
            "000000 381a44 58275e 7c3674 9e4888 bf5e9e d878b2 e894c4 "
            "f2aecf fabfd9 ffd4e5 ffe6ef 622c60 ae4c86 f4bdd4 fce8d6"
        )
    # Base scalloped tiers from real Game Freak g5_54ki02bx.png (lush mid blossom tones 2..6)
    base, pal = load_quantized("g5_54ki02bx.png", (64, 64), pal_hex, cutout=True, lo=2, hi=6)
    # Upper crown cluster from real Game Freak g5_54ki02dx.png (harmonious +1 step 4..7, ZERO white spotlight!)
    top_raw, _ = load_quantized("g5_54ki02dx.png", (64, 64), pal_hex, cutout=True, lo=4, hi=7)
    top = np.zeros_like(top_raw)
    top[:61, :62] = top_raw[3:, 2:]

    y, x = np.mgrid[:64, :64]
    img = base.copy()
    vis = img > 0

    # Deep dark-violet shading along the lower canopy belly & bottom scalloped edge for rich 3D volume
    lower_shade = np.where(y > 48, -2, np.where(y > 39, -1, 0))
    # Gentle top-left sunlight lift on upper-left scallops
    upper_lift = np.where((y < 22) & (x < 42), 1, 0)
    img = np.where(vis, np.clip(img + lower_shade + upper_lift, 1, 8), 0)

    # Crisp dark-violet outer bottom rim outline (2 px) so overlapping tiers separate cleanly in 3D
    below_empty = np.zeros_like(vis)
    below_empty[:-2, :] = ~vis[2:, :]
    below_empty[-2:, :] = True
    img = np.where(vis & below_empty & (y > 26), 1, img)

    # Composite the Game Freak crown cluster cleanly on top with a subtle 2-px under-tier crease shadow
    top_mask = top > 0
    crown_shadow = np.zeros_like(top_mask)
    crown_shadow[2:, :] = top_mask[:-2, :] & (~top_mask[2:, :])
    img = np.where(vis & crown_shadow, np.maximum(2, img - 2), img)
    img = np.where(top_mask, top, img)

    # Subtle blossom shading variation inside the crown (keep even top-left lit without center bullseye)
    img = np.where(top_mask & (y > 36), np.maximum(3, img - 1), img)
    img = np.where(top_mask & (y < 20) & (x < 38) & (img >= 6), np.minimum(8, img + 1), img)

    # Crisp hand-placed Gen 5 pixel-art blossom florets scattered across sunlit boughs (2x2 pixel-art rhythm)
    rng = np.random.RandomState(723 if lilac else 719)
    for _ in range(44):
        cy = rng.randint(6, 46) & ~1
        cx = rng.randint(8, 56) & ~1
        val = img[cy, cx]
        if val >= 4 and (y[cy, cx] < 42 or val >= 6):
            hi = 9 if val >= 7 else 8
            mid = 7 if val >= 6 else 6
            img[cy, cx] = hi
            if cx + 1 < 64 and img[cy, cx + 1] > 0:
                img[cy, cx + 1] = mid
            if cy + 1 < 64 and img[cy + 1, cx] > 0:
                img[cy + 1, cx] = mid

    return img, pal


def falls_frames():
    """16-frame animated 64x64 silky vertical moonlit-aqua waterfall curtain with sparkling vertical side streams.
    Strictly vertical falling streaks (ZERO diagonal barber-pole or horizontal wave banding!)."""
    pal = palette(CASCADE_HEX)
    rng = np.random.RandomState(2181)
    y, x = np.mgrid[:64, :64]
    coarse = _periodic_noise(64, 64, 16, rng)
    # Vertical falling water ribbons (high vertical coherence, per-column independent phase!)
    streaks = rng.uniform(-1.0, 1.0, (8, 32))
    frac = (y % 8) / 8.0
    strands = streaks[y // 8, x // 2] * (1.0 - frac) + streaks[(y // 8 + 1) % 8, x // 2] * frac
    # Fine 1-px vertical silk filaments
    fine_streaks = rng.uniform(-1.0, 1.0, (16, 64))
    frac2 = (y % 4) / 4.0
    filaments = fine_streaks[y // 4, x] * (1.0 - frac2) + fine_streaks[(y // 4 + 1) % 16, x] * frac2
    # Vertical curtain flutes + independent per-column phase (prevents diagonal stripe artifacts!)
    v_lanes = np.sin(x * 0.52) * 0.72 + np.sin(x * 1.18 + 0.7) * 0.42
    col_phase = rng.uniform(0.0, TAU, 32)[x // 2]
    margin = np.minimum(x, 63 - x)
    curve_y = 5.0 + 2.5 * ((x - 31.5) / 31.5) ** 2
    crest = np.clip(1.0 - np.abs(y - curve_y) / 4.0, 0.0, 1.0)
    mist = np.clip((y - 53.0) / 10.0, 0.0, 1.0)

    frames = []
    n_frames = 16
    for i in range(n_frames):
        # Scroll downward 4 rows per frame (16 * 4 = 64 -> exact seamless vertical loop!)
        flow = np.roll(strands * 1.05 + filaments * 0.55 + coarse * 0.30, i * 4, axis=0)
        # Gentle per-column vertical sparkle (independent column phases -> silky vertical motion, ZERO diagonal waves!)
        shimmer_v = np.sin(y * 0.19635 - i * TAU / n_frames + col_phase) * 0.85
        top_boost = np.where(y < 14, 1.1, 0.0)
        rim_w = 3.8 + top_boost + np.sin(y * 0.2945 - i * TAU / n_frames) * 0.45
        rim = np.clip((rim_w - margin) / 0.90, 0.0, 1.0)
        sheet = 5.1 + v_lanes * 0.65 + flow + shimmer_v + crest * 1.5 + mist * 1.3
        sheet -= np.maximum(0.0, curve_y - y) * 0.12
        # Sparkling vertical white side streams extending all the way to y = 0 (kept below ceiling so every texel shimmers)
        side_stream = 8.6 + flow * 0.75 + shimmer_v * 1.35
        val = np.round(sheet * (1.0 - rim) + side_stream * rim).astype(int)
        frames.append(np.clip(val, 1, 11))
    return np.asarray(frames, dtype=int), pal


def falls():
    frames, pal = falls_frames()
    return frames[0], pal


def foam_frames():
    """16-frame animated 64x16 (c0=1) billowing Gen 5 waterfall splash foam mined from c2_taki_shibu_1.png."""
    shibu_base, pal = load_quantized("c2_taki_shibu_1.png", (16, 16), CASCADE_HEX, cutout=True, lo=6, hi=10)
    # Zero top 3 rows to eliminate the stray floating single-pixel white dot in c2_taki_shibu_1.png!
    shibu_base[:3, :] = 0
    shibu_64 = np.tile(shibu_base, (1, 4))
    y, x = np.mgrid[:16, :64]

    frames = []
    n_frames = 16
    for i in range(n_frames):
        # Scroll horizontally by 2 px/frame (16 * 2 = 32 = 2x tile period -> exact seamless loop!)
        shifted = np.roll(shibu_64, i * 2, axis=1)
        pulse = np.round(np.sin(x * 0.3927 + i * TAU / n_frames) * 1.4).astype(int)
        # Organic scalloped billowing wave across bottom rows so foam never terminates on a flat bar
        bot_cut = 12.2 + 2.4 * np.abs(np.sin(x * np.pi / 9.0 - i * TAU / n_frames))
        side_taper = (x < 2) | (x > 61)
        frame = np.where(
            (shifted == 0) | (y > bot_cut) | (side_taper & (y < 5)),
            0,
            np.clip(shifted + pulse, 6, 11),
        )
        frames.append(frame)
    return np.asarray(frames, dtype=int), pal


def foam():
    frames, pal = foam_frames()
    return frames[0], pal


def eddy_frames():
    """12-frame animated 64x64 (c0=1) crisp 2-band pixel-stepped concentric aqua/lavender plunge-pool ripple arcs."""
    pal = palette(CASCADE_HEX)
    rng = np.random.RandomState(2182)
    y, x = np.mgrid[:64, :64]
    u = (x - 31.5) / 31.0
    churn = _periodic_noise(64, 64, 4, rng) + _periodic_noise(64, 64, 2, rng) * 0.6
    distance = np.hypot(u * 0.78, y / 64.0) + churn * 0.010

    frames = []
    n_frames = 12
    for i in range(n_frames):
        phase = TAU * (distance * 1.35 - i / float(n_frames))
        front = np.cos(phase)
        edge = 0.93 + front * 0.030
        # Crisp 2-band pixel-stepped concentric arcs (NO checkerboard dither, NO flashing, NO blurry glow):
        # Inner sparkling foam-aqua core -> crisp moonlit-aqua ripple ring -> steady twilight-lavender outer arc
        roll_churn = np.roll(churn, i * 5, axis=0) * 0.35
        inner = distance < edge * 0.56
        mid = (~inner) & (distance < edge * 0.80)
        outer = (~inner) & (~mid) & (distance < edge)

        val = np.zeros((64, 64), dtype=int)
        val = np.where(inner, np.clip(np.round(8.2 + front * 1.4 + roll_churn), 6, 11), val)
        val = np.where(mid, np.clip(np.round(5.4 + front * 1.2 + roll_churn), 3, 8), val)
        # Steady twilight-lavender outer plunge-pool ripple rim on every frame (indices 12..14)
        val = np.where(outer, np.clip(np.round(13.0 + front * 1.1 + roll_churn * 0.5), 12, 14), val)
        frames.append(val)
    return np.asarray(frames, dtype=int), pal


def eddy():
    frames, pal = eddy_frames()
    return frames[0], pal


def ripple_frames():
    """12-frame animated 32x32 (c0=1) shimmering shoreline/piling water foam ring."""
    pal = palette(RIPPLE_HEX)
    rng = np.random.RandomState(2183)
    y, x = np.mgrid[:32, :32]
    u = (x - 15.5) / 15.0
    v = (y - 15.5) / 15.0
    angle = np.arctan2(v, u)
    ring = np.hypot(u, v) + _periodic_noise(32, 32, 4, rng) * 0.032

    frames = []
    n_frames = 12
    for i in range(n_frames):
        phase = TAU * (ring * 2.5 - i / float(n_frames))
        wobble = 0.032 * np.sin(3.0 * angle + i * TAU / n_frames) + 0.018 * np.cos(phase)
        shimmer = 1.8 * np.sin(phase)
        band = (ring >= 0.60 + wobble) & (ring <= 0.82 + wobble)
        val = np.where(
            band,
            np.clip(np.round(8.8 + shimmer - np.abs(ring - 0.71) * 20.0), 5, 11),
            0,
        )
        frames.append(val.astype(int))
    return np.asarray(frames, dtype=int), pal


def ripple():
    frames, pal = ripple_frames()
    return frames[0], pal


def flame_frames():
    """8-frame animated 16x16 (c0=1) neutral bright flickering flame/wisp glow (vertex-color tintable)."""
    pal = palette(FLAME_HEX)
    y, x = np.mgrid[:16, :16].astype(float)

    frames = []
    n_frames = 8
    for i in range(n_frames):
        t = TAU * i / n_frames
        sway = np.sin(t) * 0.75 * np.clip((13.0 - y) / 9.0, 0.0, 1.0)
        stretch = 1.0 + 0.12 * np.cos(t) + 0.06 * np.sin(2.0 * t)
        # Teardrop flame / spirit wisp SDF centered at (7.5, 10.2), tapering gracefully upward
        dx = x - (7.5 + sway)
        dy = (y - 10.2) / stretch
        # Wider rounded base, pointed licking tip above y < 10
        width = np.where(dy < 0.0, np.maximum(0.85, 4.2 + dy * 0.44), 4.2 - dy * 0.35)
        dist = np.hypot(dx / np.maximum(0.6, width), dy / 5.4)
        # Subtle breathing shimmer across the entire flame so EVERY visible texel oscillates cleanly!
        pulse = 1.65 * np.sin(t + y * 0.35 - np.abs(dx) * 0.22)
        intensity = 2.8 + (1.0 - dist) * 11.0 + pulse
        # Keep core bright neutral white (12..15) and outer halo cleanly stepped (1..11)
        val = np.where(dist < 0.96, np.clip(np.round(intensity), 1, 15), 0)
        frames.append(val.astype(int))
    return np.asarray(frames, dtype=int), pal


def flame():
    frames, pal = flame_frames()
    return frames[0], pal


def lilies():
    """A small spray of lily pads and a pink star floating by the shore."""
    y, x = np.mgrid[:32, :32]
    img = np.zeros_like(x)
    for cx, cy, r in ((7, 8, 6), (24, 19, 5), (13, 18, 8), (25, 8, 3), (5, 27, 3)):
        dx, dy = x - cx, y - cy
        inside = (dx * dx + dy * dy < r * r) & (dx * 2 > dy - 2 if cx == 25 else (dy > 0) | (np.abs(dx) > -dy * 0.3))
        img[inside] = np.clip(4 - (dx + dy)[inside] * 3 // r, 1, 6)
        img[inside & (dx == dy)] = 7
    r = np.hypot(x - 13, y - 16)
    a = np.arctan2(y - 16, x - 13)
    img[r < 5 + 2 * np.sin(6 * a)] = 9
    img[r < 4 + 2 * np.sin(6 * a)] = 11
    img[r < 3 + np.sin(6 * a)] = 13
    img[r < 2] = 14
    return img, palette(
        "000000 163a57 1d5667 227573 259077 46ac7c 7ace8f b4e4aa "
        "643467 883676 c64178 f4679d fea8b2 fff1de ffbd56 ffffff"
    )
