"""Indexed pixel textures for the forest. Each ground tile spans 16 texels."""

import nsbtx
import numpy as np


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

    leaf = (
        "073837 09493d 075641 076a46 097946 0b8948 12964b 15a348 "
        "21af47 32ba47 48cb4c 73d957 9de55a b4ee7c d4fa94 f9ffe0"
    )
    dapple = noise(16) * 2 + noise(8) + noise(4) * 0.6 + noise(2) * 0.5
    grass = np.clip(7.4 + dapple, 4, 10).astype(int)
    for _ in range(78):
        j, i = rng.randint(2, 61, 2)
        grass[i, j : j + 2] = 5
        grass[i - 1, j - 1] = 9
        grass[i - 2, j + 1 : j + 3] = 10
    out = {"ef_sod": pixels(grass, leaf), "ef_shade": pixels(grass - 4, leaf)}
    # Bright leaf clusters over a deep cool understorey, with a separate
    # cutout crest so the player walks between the two rows of blades.
    blades = np.zeros((16, 16), int)
    for ox, oy, direction in [(5, 9, -1), (10, 9, 1), (7, 10, 0), (4, 14, -1), (11, 14, 1), (7, 15, 0)]:
        for k in range(8):
            j = ox + direction * (k * k // 11)
            r = min(2, (8 - k) // 2)
            blades[oy - k, max(0, j - r - 1) : j + r + 2] = 2
            blades[oy - k, max(0, j - r) : j + r + 1] = 5 + k
            blades[oy - k, j] = 8 + k // 2
    blades[blades == 0] = 1
    out["ef_brush"] = pixels(blades, leaf)
    blades = blades.copy()
    blades[blades == 1] = 0
    out["ef_tips"] = pixels(blades, leaf)

    # Each crown layer is a separate sloping card with a faceted silhouette.
    u, v = (x - 31.5) / 31, (y - 31.5) / 30
    r = np.maximum(np.abs(u) + 0.35 * np.abs(v), np.abs(v) + 0.35 * np.abs(u))
    r += noise(4) * 0.034 + noise(2) * 0.014
    f = 10 - 5.5 * r - 2.5 * v - u + noise(4) * 0.8 + noise(2) * 0.45
    f += np.where(np.sin(16 * r + np.sin(u * 5)) > 0.45, 0.5, -0.3)
    for name, offset in [("ef_oak", -1), ("ef_crown", 1), ("ef_sun", 2)]:
        out[name] = pixels(np.where(r < 1, np.clip(f + offset, 1, 13), 0), leaf)
    # Foliage shadow, with an irregular edge at the trunk.
    out["ef_root"] = pixels(np.where(r < 1, np.clip(1 + r * 3 + noise(4), 1, 4), 0), leaf)
    soil = (
        "271e1f 362725 453026 563a29 66452d 755234 875f3a 946c44 "
        "a87e4e bc935f d8b77e 1f5329 276e31 248c37 24a943 64c545"
    )
    # Jointed basalt with a thin hanging turf lip. Avoid horizontal brick seams.
    columns = 3 * np.cos((x + noise(8) * 3) * np.pi / 8) + noise(4) * 1.4
    cliff = np.clip(5 + columns + noise(8) * 2 + noise(2) * 0.75 - y / 36, 1, 9)
    edge = (6 + noise(4) * 3 + noise(2) * 2).astype(int)
    cliff = np.where(y < edge, np.clip(15 - y * 0.6 + noise(2), 11, 15), cliff)
    cliff = np.where(y == edge, 1, cliff)
    out["ef_cliff"] = pixels(cliff, soil)
    out["ef_bark"] = pixels(np.clip(4 + 2.7 * np.sin(0.79 * x + noise(8)) + noise(4) + noise(2), 1, 8), soil)
    out["ef_stone"] = pixels(np.clip(6 + dapple + noise(2), 2, 10), soil)
    out["ef_plank"] = pixels(
        np.where(x % 8 == 0, 1, np.where(x % 8 == 1, 10, 6 + noise(4) + noise(2) + x % 8 * 0.3)), soil
    )
    out["ef_log"] = pixels(
        np.clip(6 + noise(4) * 2 + noise(2) * 1.5, 1, 10),
        "1e2930 37422a 424a2a 4b592f 596638 637239 717c43 83934d "
        "8b9d56 9cb866 b0cc76 8a8945 dab779 e6ce84 ffe79f fff4bc",
    )
    radius = np.hypot(u, v)
    rings = 7.7 + np.sin(29 * radius + noise(8) * 0.9) * 1.5 + noise(2) * 0.4
    out["ef_rings"] = pixels(np.where(radius > 0.92, 3, np.where(radius < 0.16, 5, rings)), soil)
    out["ef_dark"] = pixels(np.clip(radius**3 * 5 + noise(4) * 0.6, 0, 5), soil)
    out["ef_cap"] = pixels(
        np.clip(8 + dapple, 4, 11),
        "42292e 6a4241 856359 9e7963 b99077 cba481 deb790 eacd9f "
        "f3dcaf ffeac1 fff2d5 fffff4 bc7650 e29963 f2ab72 ffd58e",
    )
    aqua = (
        "08334c 074460 075375 075f89 0b6b9d 107aad 188ab8 229cc7 36acce "
        "50c0cf 64d2d5 82dcdb a4ebed bff5ee defaff ffffff"
    )
    lake = 5 + noise(8) * 1.6 + noise(4) * 0.65 + np.sin(0.3927 * y + noise(8) * 2) * 0.65
    lake += (np.cos(0.589 * y + noise(8) * 2) > 0.95) * (noise(4) > 0.2) * 2.5
    out["ef_stream"] = pixels(lake, aqua)
    ring = radius + noise(4) * 0.065
    out["ef_ripple"] = pixels(
        np.where(abs(ring - 0.68) < 0.075, 13, np.where(abs(ring - 0.88) < 0.04, 8, 0)), aqua
    )
    out["ef_eddy"] = pixels(np.where(ring < 1, np.where(ring > 0.9, 11, 8 + noise(4) + noise(2)), 0), aqua)
    spray = 10 + noise(8) * 0.52 + noise(2) * 0.58
    spray += rng.uniform(-1.6, 1.6, 64)[x] + np.maximum(0, y - 47) * 0.4
    spray = np.where((x < 4) | (x > 59) | (y < 4), 14, spray)
    out["ef_falls"] = pixels(np.clip(spray, 6, 15), aqua)
    foam = np.clip(15 - y * 0.2 + noise(4) * 3 + noise(2) * 3, 9, 15)
    out["ef_foam"] = pixels(np.where(y < 32 + noise(8) * 16 + noise(2) * 6, foam, 0), aqua)
    flecks = np.zeros_like(x)
    for _ in range(24):
        j, i = rng.randint(3, 60, 2)
        flecks[i, j - 1 : j + 2] = 11
        flecks[i - 1, j] = 13
    out["ef_leaf"] = pixels(flecks, leaf)
    return out


CUTOUT = {"ef_ripple", "ef_eddy", "ef_oak", "ef_crown", "ef_sun", "ef_tips", "ef_root", "ef_foam", "ef_leaf"}


def pack():
    textures_out, palettes, defs = [], [], []
    for name, (img, pal) in textures().items():
        h, w = img.shape
        assert img.min() >= 0 and img.max() < 16
        data = (img[:, ::2] | img[:, 1::2] << 4).astype("uint8").tobytes()
        textures_out.append({"name": name, "fmt": 3, "w": w, "h": h, "c0": int(name in CUTOUT), "data": data})
        palettes.append({"name": name, "colors": [nsbtx.bgr555(c) for c in pal], "pltt4": 0})
        defs.append(
            {
                "name": name,
                "texture": name,
                "palette": name,
                "size": [w, h],
                "repeat": [True, True],
                "polygon_attr": {
                    "lights": 0 if name == "ef_falls" else 1,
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
    return blob, defs
