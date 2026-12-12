"""Route 218 pixel art. Indexed colours, explicitly drawn at world resolution."""
import numpy as np


def palette(hexes):
    return [tuple(bytes.fromhex(c)) for c in hexes.split()]


def rose_window():
    """Moonstone pavement around the fountain. Origin (87,743), 16 pixels/tile."""
    y, x = np.mgrid[-128:128, -128:128] + .5
    r = np.hypot(x, y)
    a = np.arctan2(y, x)
    octagon = np.maximum.reduce([abs(x), abs(y), (abs(x) + abs(y)) / np.sqrt(2)])
    rng = np.random.RandomState(218)
    # Staggered lilac flagstones outside the rose, radial cut glass inside.
    u = (x + 8 * (y // 8 % 2)) % 16
    v = y % 8
    field = rng.randint(0, 3, (32, 17))[(y.astype(int) + 128) // 8, ((x + 128 + 8 * (y // 8 % 2)) // 16).astype(int)]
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
    for phase, length, width, dark, light in [(np.pi/8, 73, 14, 13, 14), (0, 75, 19, 5, 15)]:
        theta = (a - phase + np.pi/8) % (np.pi/4) - np.pi/8
        d = r * np.cos(theta)
        # Pointed petals with gold bezels and a bright vein.
        f = abs(r * np.sin(theta)) / width + ((d - 42) / (length - 42)) ** 2
        img[f < 1.05] = 1
        img[f < .96] = 12
        img[f < .85] = np.where(theta[f < .85] < 0, light, dark)
        img[(f < .62) & (abs(theta) < .018)] = 10
    for n in range(32):
        angle = n * np.pi/16
        dx, dy = abs(x - 85*np.cos(angle)), abs(y - 85*np.sin(angle))
        star = np.sqrt(dx) + np.sqrt(dy)
        img[star < (2.85 if n % 2 == 0 else 1.85)] = 12 if n % 4 else 14
        img[star < 1.65] = 10
    img[octagon < 37] = 11
    img[octagon < 35] = 2
    img[octagon < 33] = 0
    return img, palette("251c44 382e61 51427f 685496 8c76b0 569db1 9684b2 b29fca beadd2 c9b7db "
                        "fff6dc b66a62 fac275 c85a90 f79dc1 88d7d2")


def crown(lilac):
    """Overlapping boughs, each outlined underneath with a spray of lit florets."""
    rng = np.random.RandomState(719)
    y, x = np.mgrid[:64, :64]
    img = np.zeros((64, 64), int)
    for cx, cy, rx, ry in [(32, 33, 26, 24)] + [
            (32 + np.cos(a)*r, 32 + np.sin(a)*r*.86, rng.randint(8, 12), rng.randint(8, 13))
            for r, count in [(22, 15), (13, 9), (4, 3)] for a in np.arange(count)*2*np.pi/count]:
        dx, dy = (x-cx)/rx, (y-cy)/ry
        f = dx*dx + dy*dy + rng.uniform(-.16, .16, x.shape)
        tone = 7 - .085*(cy-24) - .06*(cx-28) - 2*dy - dx - 2*f + rng.normal(0, .65, x.shape)
        img[f < 1] = np.clip(tone[f < 1], 2, 10)
        img[(f < 1) & (f > .78) & (dy > .2)] = 1
    for _ in range(115):
        i, j = rng.randint(2, 62, 2)
        if img[i, j] >= 4:
            img[i-1:i+2, j] = img[i, j-1:j+2] = rng.choice([9, 10, 11])
            img[i, j] = 12
    return img, palette("000000 35234e " + (
        "48347a 584396 7258ac 8565bd 9b7bd1 b593e4 d6acf4 e8ccff fdf1ff " if lilac else
        "6e3668 953e73 b84d81 d3618f e97da2 f59eb6 fac2c9 ffd5d6 ffe8dc ")
        + "fff8df ffc766 382645 753f61 985071")


def falls():
    y, x = np.mgrid[:32, :32]
    rng = np.random.RandomState(151)
    f = 5 + rng.uniform(-2, 2, 32)[x] + 1.4*np.cos(.2*y+x) - y*.07
    f += np.maximum(0, 5 - y) + np.maximum(0, y + rng.randint(0, 5, 32)[x] - 27)
    return np.clip(f, 0, 10), palette("324390 425aba 427ed0 48a2d3 56c3d6 80dae7 a4ecff c8f2ff "
                                      "dbfaff e8ffff ffffff 423164 7a4c87 ce739e ffb877 fff4b2")


def lilies():
    """A small spray of lily pads and a pink star floating by the shore."""
    y, x = np.mgrid[:32, :32]
    img = np.zeros_like(x)
    for cx, cy, r in ((7, 8, 6), (24, 19, 5), (13, 18, 8), (25, 8, 3), (5, 27, 3)):
        dx, dy = x-cx, y-cy
        inside = (dx*dx + dy*dy < r*r) & (dx*2 > dy-2 if cx == 25 else (dy > 0) | (abs(dx) > -dy*.3))
        img[inside] = np.clip(4 - (dx + dy)[inside] * 3 // r, 1, 6)
        img[inside & (dx == dy)] = 7
    r = np.hypot(x-13, y-16)
    a = np.arctan2(y-16, x-13)
    img[r < 5 + 2*np.sin(6*a)] = 9
    img[r < 4 + 2*np.sin(6*a)] = 11
    img[r < 3 + np.sin(6*a)] = 13
    img[r < 2] = 14
    return img, palette("000000 163a57 1d5667 227573 259077 46ac7c 7ace8f b4e4aa "
                        "643467 883676 c64178 f4679d fea8b2 fff1de ffbd56 ffffff")
