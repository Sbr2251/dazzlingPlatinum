"""The pieces both halves of Canalave share: one paving, one kerb, one quay wall, one lamp, one bench, and the boats.

Role canalave writes this file and role harbour draws with it, so the join at world z 704 can't show two towns
meeting. Everything draws on a kit.Piece in chunk-local tiles, y 0 is the town's ground, and the camera looks
north. The colours come from the original set 015 -- the pale green-grey flags of c02_base, the blue-grey of
c02_road for the darker quay rows, sea's blue, and c2_light's red -- redrawn at Platinum's own scale of about
16 texels a tile, with a few clear steps of colour and no noise.

Two conventions matter. paving() lays its picture by world tiles, so a builder passes world=(the chunk origin)
and the flags run on across chunk edges without a seam. quay_wall() and kerb() take a polyline of (x, z) points,
and for the wall the land is on the left of the line as you walk it: walk the west quay of the canal northwards
and the east quay southwards, and both walls face the water.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import city_kit  # noqa: E402,F401  (puts the valley kit on the path)

sys.path.insert(0, str(city_kit.ROOT / "tools/valley_windworks"))
import kit  # noqa: E402

UP = (0, 1, 0)


# ---------------------------------------------------------------- textures

def _flags():
    """Four tiles of Canalave flags, after Platinum's own smaller, squarer stones.

    Each half-tile row is cut differently -- a whole flag here, a split pair there, the joints never lining up
    with the row above -- and neighbours differ by one step of grey-green. Two earlier versions missed in
    opposite directions: an inset square in every tile read as a mint grid, and two-tile slabs read as bricks.
    """
    img = np.zeros((64, 64), "uint8")
    rows = [(16, 8, 16, 24), (8, 16, 24, 16), (24, 16, 8, 16), (16, 24, 16, 8),
            (12, 16, 20, 16), (20, 12, 16, 16), (16, 16, 12, 20), (8, 20, 16, 20)]
    tones = (2, 5, 4, 2, 5, 2, 4, 5)
    for row, widths in enumerate(rows):
        y, x0 = row * 8, 0
        for k, w in enumerate(widths):
            base = tones[(row * 2 + k) % len(tones)]
            a = img[y:y + 8, x0:x0 + w]
            a[:] = base
            a[:, 0] = 0
            a[:, 1] = 3
            a[:, -1] = 1
            if (row * 3 + k) % 5 == 2 and w >= 16:      # a worn patch on some flags
                a[5:7, 4:9] = 3
            if (row + k * 2) % 6 == 3:
                a[6:8, -4:-1] = 1
            x0 += w
        img[y] = 0
        img[y + 1] = np.where(img[y + 1] == 0, 0, 3)
        img[y + 7] = np.where(img[y + 7] == 0, 0, 1)
    return img


def _ashlar(w=64, h=32, courses=2, algae=True):
    """Coursed stone blocks, staggered, each with a lit top and a shaded foot. The bottom course goes green
    where it meets the water."""
    img = np.zeros((h, w), "uint8")
    edges = [round(h * i / courses) for i in range(courses + 1)]
    for c in range(courses):
        y0, y1 = edges[c], edges[c + 1]
        for x in range(w):
            k = (x + (8 if c % 2 else 0)) % 16
            block = (x + (8 if c % 2 else 0)) // 16
            img[y0:y1, x] = 0 if k == 0 else 4 if k == 1 else 1 if k == 15 else 2 + (block + c * 2) % 2
        img[y0] = 0
        img[y0 + 1] = np.where(img[y0 + 1] == 0, 0, 4)
        img[y1 - 1] = np.where(img[y1 - 1] == 0, 0, 1)
    if algae:
        img[h - 4:] = np.where(img[h - 4:] == 0, 0, 5)
        img[h - 5, ::3] = np.where(img[h - 5, ::3] == 0, 0, 5)
    return img


def _coping():
    """The top of the quay parapet: pale slabs a tile long, a joint between each, and a worn light middle."""
    img = np.full((16, 32), 2, "uint8")
    img[2:14] = 3
    img[4:12] = 4
    img[:2] = img[14:] = 1
    img[0] = img[15] = 0
    img[:, 0] = img[:, 16] = 0
    img[:, 1] = img[:, 17] = 4
    img[:, 15] = img[:, 31] = 1
    return img


def _water(phase=0):
    """Calm canal water over eight tiles, in sea's blue.

    Broad patches come from a wrapping grid of values, smoothed and then stepped, so nothing in the picture has
    a straight end and the repeat doesn't show on open sea. The earlier diagonal bands did both. The engine
    adds the glints, so the picture itself stays quiet and the steps stay close together."""
    n, cells = 128, 8
    rng = np.random.default_rng(48)
    grid = rng.uniform(-1, 1, (cells, cells))
    fine = rng.uniform(-1, 1, (16, 16))

    def smooth(g, shift):
        c = len(g)
        yy, xx = np.mgrid[:n, :n]
        fy, fx = (yy + shift) / n * c, (xx + shift * 2) / n * c
        iy, ix = np.floor(fy).astype(int) % c, np.floor(fx).astype(int) % c
        ty, tx = fy - np.floor(fy), fx - np.floor(fx)
        ty, tx = ty * ty * (3 - 2 * ty), tx * tx * (3 - 2 * tx)
        a = g[iy, ix] * (1 - tx) + g[iy, (ix + 1) % c] * tx
        b = g[(iy + 1) % c, ix] * (1 - tx) + g[(iy + 1) % c, (ix + 1) % c] * tx
        return a * (1 - ty) + b * ty

    field = smooth(grid, phase * 3) + .35 * smooth(fine, phase * 5)
    img = np.where(field < -.38, 0, np.where(field < .18, 1, np.where(field < .62, 2, 3))).astype("uint8")
    rng = np.random.default_rng(9)
    for _ in range(46):                                 # short pale dashes, wrapped and shifted by the frame
        x, y = int(rng.integers(0, n)), int(rng.integers(0, n))
        x = (x + phase * 3) % n
        for k in range(3 + int(rng.integers(0, 4))):
            img[y, (x + k) % n] = 4
    return img


def _foam(phase=0):
    """A thin pale line where the water meets a wall. v 0 is the wall; the line breaks up as it leaves it."""
    img = np.zeros((16, 64), "uint8")
    for x in range(64):
        if (x + phase * 3) % 11 != 5:
            img[0, x] = 2
        if (x * 7 + phase * 5) % 13 < 8:
            img[1, x] = 1
        if (x * 5 + phase * 7) % 17 < 5:
            img[2, x] = 1
        if (x * 11 + phase * 3) % 23 < 3:
            img[3, x] = 1
    return img


def _wood():
    """Timber with the grain running along u: long bands and a dark line now and then."""
    img = np.zeros((32, 32), "uint8")
    rows = [2, 2, 3, 2, 1, 2, 3, 3, 2, 2, 1, 2, 2, 3, 2, 0,
            2, 3, 2, 2, 1, 3, 2, 2, 2, 1, 2, 3, 3, 2, 1, 2]
    for y, tone in enumerate(rows):
        img[y] = tone
    for y, x0, x1, tone in ((5, 4, 18, 3), (11, 16, 30, 1), (18, 2, 13, 1), (24, 18, 31, 3), (29, 6, 20, 1)):
        img[y, x0:x1] = tone
    return img


def _planks():
    """Deck planks running along u, each a quarter tile across, with a dark joint and a pale worn middle."""
    img = np.zeros((32, 32), "uint8")
    for i in range(4):
        a = img[i * 8:(i + 1) * 8]
        a[:] = 2 + i % 2
        a[0] = 0
        a[1] = 4
        a[6] = a[7] = 1
        a[3, (i * 9) % 24:(i * 9) % 24 + 9] = 4
        a[:, (i * 13 + 7) % 32] = 0                     # butt joints, staggered
    return img


def _glass():
    """Lamp glass alone in the texture, because the engine finds cvp_lamp by name and pools warm light under it
    after dark. Pale in the day, with a bright core."""
    img = np.zeros((32, 32), "uint8")
    for y in range(32):
        img[y] = 1 if y < 4 or y > 27 else 2 if y < 9 or y > 22 else 3
    img[12:20, 6:26] = 4
    img[14:18, 11:21] = 5
    img[:, ::8] = 0                                     # glazing bars
    img[:2] = img[30:] = 0
    return img


def _hull():
    """A ferry's side, v 0 at the gunwale: white paint, the blue band, white again, and a dark waterline."""
    img = np.full((32, 32), 3, "uint8")
    img[:2] = 5                                         # teak rail
    img[2:5] = 4
    img[5:11] = 1                                       # blue band
    img[5] = img[10] = 2
    img[24:28] = 2
    img[28:] = 0
    return img


def _cabin(front=False):
    """A wheelhouse in the ferries' white: blue windows with sky in the glass, and a door aft on the side."""
    img = np.full((32, 64), 3, "uint8")
    img[:3] = 4
    img[29:] = 2
    for x0, x1 in ([(6, 26), (38, 58)] if front else [(4, 18), (22, 36)]):
        img[6:18, x0:x1] = 0
        img[7:17, x0 + 1:x1 - 1] = 1
        img[7:11, x0 + 2:x0 + 8] = 5
    if not front:
        img[6:30, 44:58] = 0
        img[7:29, 45:57] = 6
        img[8:16, 47:55] = 1
        img[19:21, 53:56] = 5
    return img


def _slats():
    """The red bench slats the original benches have, with a dark gap between boards."""
    img = np.zeros((32, 32), "uint8")
    for i in range(4):
        a = img[i * 8:(i + 1) * 8]
        a[:] = 2
        a[0] = 0
        a[1] = 4
        a[6:] = 1
        a[3, (i * 7) % 24:(i * 7) % 24 + 8] = 3
    return img


def _links():
    """Chain, cut out: alternating links along u."""
    img = np.zeros((8, 32), "uint8")
    for i in range(4):
        x = i * 8
        if i % 2:
            img[2:6, x + 1:x + 7] = 1
            img[3:5, x + 2:x + 6] = 0
            img[2, x + 1:x + 7] = 2
        else:
            img[3:5, x:x + 8] = 1
            img[3, x:x + 8] = 2
    return img


def _shade():
    """A soft contact shadow, so nothing that stands looks pasted on."""
    img = np.zeros((32, 32), "uint8")
    for y in range(32):
        for x in range(32):
            d = math.hypot((x - 15.5) / 15.5, (y - 15.5) / 15.5)
            img[y, x] = 8 * max(0, min(24, round(27 * (1 - d * d)))) if d < 1 else 0
    return img


def textures():
    """Every cvp_ picture. cvp_lamp, cvp_water and cvp_foam carry those names because the engine gives them its
    night and water treatment, so they contain only lamp glass, water and the foam line."""
    tex = kit.tex
    water, foam = [_water(i) for i in range(4)], [_foam(i) for i in range(4)]
    return {
        "cvp_pave": tex(_flags(), "7d968a 8da496 abc0af c4d2bd a2b7a6 b2c2ae"),
        "cvp_pavedk": tex(_flags(), "55666e 667a82 82969c 9db0b2 748a90 8b9ea2"),
        "cvp_stone": tex(_ashlar(), "3e4646 525e5e 768484 879494 b0bcbc 3d5a52"),
        "cvp_coping": tex(_coping(), "626a6a 838b8b 9ca8a8 b4c0c0 cdd5d5"),
        "cvp_water": tex(water[0], "256ad2 296ade 2e74e2 3d84ea 8bc5ff", frames=water, ticks=9),
        "cvp_foam": tex(foam[0], "000000 b4dcf6 eefaff", "cut", frames=foam, ticks=9),
        "cvp_lamp": tex(_glass(), "2e3642 d8b068 f0d488 f8e6a8 fcf2c8 fffae0", lit=False),
        "cvp_iron": tex(np.tile(np.array([[1, 1, 2, 1]], "uint8"), (16, 4)), "232a33 333d4a 4a5a6a 7b8b9c"),
        "cvp_wood": tex(_wood(), "4a3018 644424 86603a a87e52 c49c6a"),
        "cvp_plank": tex(_planks(), "3d2812 644424 94704a a87e52 c8a673"),
        "cvp_red": tex(np.full((16, 16), 1, "uint8"), "5e1a14 8c2f24 a04030 b85a44"),
        "cvp_white": tex(np.full((16, 16), 1, "uint8"), "b4bdbd e6eeee ffffff"),
        "cvp_bench": tex(_slats(), "3d1410 6a241c 94382a b4523d c86a4a"),
        "cvp_hull": tex(_hull(), "24303e 1d4e8b 94a4b4 eef2f2 ffffff 94704a"),
        "cvp_cabside": tex(_cabin(), "24303e 2e6aa8 94a4b4 eef2f2 ffffff b4dcf6 1d4e8b"),
        "cvp_cabfront": tex(_cabin(True), "24303e 2e6aa8 94a4b4 eef2f2 ffffff b4dcf6 1d4e8b"),
        "cvp_blue": tex(np.full((16, 16), 1, "uint8"), "16365e 1d4e8b 2e6aa8 5a94c5"),
        "cvp_chain": tex(_links(), "000000 2e3642 7b8b9c", "cut"),
        "cvp_rope": tex(np.tile(np.array([[1, 2, 1, 0]], "uint8"), (8, 4)), "644424 a87e52 c8a673"),
        "cvp_shadow": tex(_shade(), "1c2a2e " * 8, "soft"),
    }


# ---------------------------------------------------------------- small helpers

def _shadow(p, x, z, w, d=None, y=0.012):
    p.flat("cvp_shadow", x - w / 2, z - (d or w) / 2, x + w / 2, z + (d or w) / 2, y,
           uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))


def _seg(a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dz) or 1
    d = (dx / n, dz / n)
    return d, (d[1], -d[0]), n          # direction, left-hand normal, length


def _prism(p, a, b, o0, o1, y0, y1, top, side, cap_a=True, cap_b=True, rate=0.25, v0=0.0, v1=1.0):
    """One straight run of a low wall or kerb between offsets o0..o1 (left is positive), with ends."""
    d, left, n = _seg(a, b)
    pt = lambda q, o, y: (q[0] + left[0] * o, y, q[1] + left[1] * o)  # noqa: E731
    u = n * rate
    p.quad(top, pt(a, o0, y1), pt(b, o0, y1), pt(b, o1, y1), pt(a, o1, y1),
           [(0, 0), (u, 0), (u, 1), (0, 1)], UP, div=(max(1, round(n)), 1))
    p.quad(side, pt(a, o0, y1), pt(a, o0, y0), pt(b, o0, y0), pt(b, o0, y1),
           [(0, v0), (0, v1), (u, v1), (u, v0)], (-left[0], 0, -left[1]), div=(max(1, round(n)), 1))
    p.quad(side, pt(b, o1, y1), pt(b, o1, y0), pt(a, o1, y0), pt(a, o1, y1),
           [(0, v0), (0, v1), (u, v1), (u, v0)], (left[0], 0, left[1]), div=(max(1, round(n)), 1))
    if cap_b:
        p.quad(side, pt(b, o0, y1), pt(b, o0, y0), pt(b, o1, y0), pt(b, o1, y1),
               [(0, v0), (0, v1), (.1, v1), (.1, v0)], (d[0], 0, d[1]))
    if cap_a:
        p.quad(side, pt(a, o1, y1), pt(a, o1, y0), pt(a, o0, y0), pt(a, o0, y1),
               [(0, v0), (0, v1), (.1, v1), (.1, v0)], (-d[0], 0, -d[1]))


def _basis(a, b):
    d = [b[i] - a[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in d)) or 1
    d = tuple(v / n for v in d)
    up = (0, 1, 0) if abs(d[1]) < .9 else (1, 0, 0)
    u = (d[1] * up[2] - d[2] * up[1], d[2] * up[0] - d[0] * up[2], d[0] * up[1] - d[1] * up[0])
    m = math.sqrt(sum(v * v for v in u)) or 1
    u = tuple(v / m for v in u)
    v = (u[1] * d[2] - u[2] * d[1], u[2] * d[0] - u[0] * d[2], u[0] * d[1] - u[1] * d[0])
    return d, u, v, n


# ---------------------------------------------------------------- ground and water edges

def paving(p, x0, z0, x1, z1, y=0, world=(0, 0)):
    """Canalave's one paving over a rectangle, laid by world tiles so it doesn't seam at chunk edges.
    world is the chunk's origin in world tiles."""
    _flat_world(p, "cvp_pave", x0, z0, x1, z1, y, world)


def paving_dark(p, x0, z0, x1, z1, y=0, world=(0, 0)):
    """The same flags in the original road's blue-grey, for the few rows that follow a quay."""
    _flat_world(p, "cvp_pavedk", x0, z0, x1, z1, y, world)


def water(p, x0, z0, x1, z1, y=-0.5, world=(0, 0)):
    """Canal water over a rectangle, laid by world tiles like the paving. Its picture covers eight tiles, which
    is what keeps the repeat off open sea."""
    _flat_world(p, "cvp_water", x0, z0, x1, z1, y, world, span=8)


def _flat_world(p, mat, x0, z0, x1, z1, y, world, span=4):
    if x1 - x0 <= 0 or z1 - z0 <= 0:
        return
    uv = [((x0 + world[0]) / span, (z0 + world[1]) / span), ((x0 + world[0]) / span, (z1 + world[1]) / span),
          ((x1 + world[0]) / span, (z1 + world[1]) / span), ((x1 + world[0]) / span, (z0 + world[1]) / span)]
    p.flat(mat, x0, z0, x1, z1, y, uv=uv)


def kerb(p, points, y=0):
    """A low stone kerb along a polyline, centred on the line: the edge a lawn meets the paving with."""
    for i, (a, b) in enumerate(zip(points, points[1:])):
        _prism(p, a, b, -.10, .10, y - .02, y + .09, "cvp_coping", "cvp_stone",
               cap_a=i == 0, cap_b=i == len(points) - 2, rate=.5, v0=.55, v1=1)


def quay_wall(p, points, y=0, water=-0.5):
    """A canal wall along a polyline, land on the left: a coursed stone face down under the water, a low parapet
    of the same stone with pale coping slabs on top, and the thin foam line where the water touches it.

    The line itself is the water's edge. The parapet stands .40 tall and reaches .40 onto the land, which guards
    the drop without hiding the canal from the street; the original white railing was .50 and plainer.
    """
    quay_face(p, points, y, water)
    parapet(p, points, y)


def quay_face(p, points, y=0, water=-0.5):
    """Just the stone face and the foam line, for a stretch a bridge or a pier opens in the parapet, or for the
    wooded end of a canal where nobody walks."""
    for a, b in zip(points, points[1:]):
        d, left, n = _seg(a, b)
        pt = lambda q, o, yy: (q[0] + left[0] * o, yy, q[1] + left[1] * o)  # noqa: E731
        p.quad("cvp_stone", pt(a, 0, y + .02), pt(a, 0, water - .22), pt(b, 0, water - .22), pt(b, 0, y + .02),
               [(0, 0), (0, 1), (n / 4, 1), (n / 4, 0)], (-left[0], 0, -left[1]), div=(max(1, round(n)), 1))
        p.quad("cvp_shadow", pt(a, 0, water + .008), pt(b, 0, water + .008), pt(b, -.55, water + .008),
               pt(a, -.55, water + .008), [(.5, .5), (.5, .5), (.5, .98), (.5, .98)], UP, div=(max(1, round(n)), 1))
        p.quad("cvp_foam", pt(a, 0, water + .012), pt(b, 0, water + .012), pt(b, -.30, water + .012),
               pt(a, -.30, water + .012), [(0, 0), (n / 4, 0), (n / 4, 1), (0, 1)], UP, div=(max(1, round(n)), 1))


def parapet(p, points, y=0):
    """Just the low stone parapet and its coping, land on the left of the line."""
    for i, (a, b) in enumerate(zip(points, points[1:])):
        first, last = i == 0, i == len(points) - 2
        _prism(p, a, b, .02, .34, y - .02, y + .30, "cvp_stone", "cvp_stone", first, last, rate=.25, v0=.35, v1=1)
        _prism(p, a, b, -.06, .40, y + .30, y + .40, "cvp_coping", "cvp_coping", first, last, rate=.5)


# ---------------------------------------------------------------- street furniture

def lamp(p, x, z, y=0):
    """Canalave's lamp: a dark iron post with a white globe, the shape the original quay globes had, lit at night
    through cvp_lamp. It stands about 1.9 tiles, so it never hides a person behind it."""
    with p.at(x, y, z):
        _shadow(p, 0, 0, .75)
        p.tube("cvp_iron", [(.17, 0), (.17, .08), (.11, .14), (.08, .22), (.055, 1.18), (.09, 1.24), (.09, 1.30)],
               n=8, rate=(.25, 1), smooth=False)
        p.tube("cvp_lamp", [(.07, 1.28), (.19, 1.38), (.25, 1.55), (.19, 1.72), (.07, 1.82)], n=10, rate=(.1, 1.4))
        p.tube("cvp_iron", [(.13, 1.80), (.05, 1.90), (.02, 1.97)], n=8, rate=(.25, 1), smooth=False)


def post(p, x, z, y=0):
    """The canal's red and white post, redrawn where Platinum put c2_light: a stone foot, red paint, a white band
    with the lamp glass in it, and a red cap. The glass is why it lights at night, as the original did."""
    with p.at(x, y, z):
        _shadow(p, 0, 0, .9)
        p.box("cvp_stone", .62, .14, .62, top="cvp_coping")
        p.tube("cvp_red", [(.24, .12), (.22, .20), (.20, .78)], n=10, rate=(.2, 1))
        p.tube("cvp_white", [(.21, .78), (.21, .88)], n=10, rate=(.2, 1))
        p.tube("cvp_lamp", [(.20, .88), (.20, 1.34)], n=10, rate=(.1, 1.6))
        p.tube("cvp_white", [(.21, 1.34), (.21, 1.44)], n=10, rate=(.2, 1))
        p.tube("cvp_red", [(.25, 1.44), (.25, 1.54), (.17, 1.66), (.05, 1.76)], n=10, rate=(.2, 1))


def bench(p, x, z, y=0, yaw=0):
    """A bench in the original's red slats on iron ends, 1.8 tiles long. yaw 0 faces the camera."""
    with p.at(x, y, z, yaw=yaw):
        _shadow(p, 0, 0, 2.0, .9)
        for s in (-1, 1):
            p.box("cvp_iron", .09, .42, .52, x=s * .78, z=.02)
            p.box("cvp_iron", .09, .86, .09, x=s * .78, z=-.22)
            p.box("cvp_wood", .12, .06, .58, y=.62, x=s * .78, z=.02)
        p.box("cvp_bench", 1.8, .07, .50, y=.42, z=.04, top="cvp_bench")
        with p.at(0, .50, -.24, pitch=-9):
            p.box("cvp_bench", 1.8, .15, .06, y=.02, front="cvp_bench")
            p.box("cvp_bench", 1.8, .15, .06, y=.25, front="cvp_bench")


def bollard(p, x, z, y=0):
    """A short iron mooring post with a cap. Only where a boat is actually tied up."""
    with p.at(x, y, z):
        _shadow(p, 0, 0, .6)
        p.tube("cvp_iron", [(.15, 0), (.15, .06), (.10, .12), (.09, .38), (.14, .44), (.14, .50), (.08, .56)],
               n=10, rate=(.25, 1.2), smooth=False)


# ---------------------------------------------------------------- beams, chain and rope

def timber(p, a, b, r):
    """A square timber from a to b, both (x, y, z), r its half-thickness. The grain runs along the beam and the
    ends are capped, so a brace that meets a post reads as joined rather than overlapping."""
    _beam(p, "cvp_wood", a, b, r)


def iron(p, a, b, r):
    """The same beam in iron: straps, tie rods and railings."""
    _beam(p, "cvp_iron", a, b, r)


def _beam(p, mat, a, b, r):
    d, u, v, n = _basis(a, b)
    neg = lambda q: tuple(-k for k in q)  # noqa: E731
    corners = [(u, v), (v, neg(u)), (neg(u), neg(v)), (neg(v), u)]
    pt = lambda q, s, t: tuple(q[i] + (s[i] + t[i]) * r for i in range(3))  # noqa: E731
    for s, t in corners:
        p.quad(mat, pt(a, s, t), pt(a, s, neg(t)), pt(b, s, neg(t)), pt(b, s, t),
               [(0, 0), (0, 2 * r), (n, 2 * r), (n, 0)], s, div=(max(1, round(n * 2)), 1))
    for q, sgn in ((a, -1), (b, 1)):
        c = [pt(q, s, t) for s, t in corners]
        if sgn < 0:
            c = c[::-1]
        p.quad(mat, c[0], c[1], c[2], c[3], [(0, 0), (0, .2), (.2, .2), (.2, 0)], tuple(sgn * k for k in d))


def chain(p, a, b):
    """Chain from a to b, both (x, y, z), as two crossed strips of links so it reads from any side. It runs
    straight and taut, because a lift bridge's chain is carrying something."""
    _strip(p, "cvp_chain", a, b, .055, 2.0)


def rope(p, a, b, sag=.12):
    """A mooring rope from a to b with a little sag in it, in three spans."""
    pts = [tuple(a[k] + (b[k] - a[k]) * (i / 3) - (sag * 4 * (i / 3) * (1 - i / 3) if k == 1 else 0)
                 for k in range(3)) for i in range(4)]
    for q, r in zip(pts, pts[1:]):
        _strip(p, "cvp_rope", q, r, .085, 3.0)


def _strip(p, mat, a, b, w, rate):
    d, u, v, n = _basis(a, b)
    for s in (u, v):
        pt = lambda q, k, s=s: tuple(q[i] + s[i] * k for i in range(3))  # noqa: E731
        p.quad(mat, pt(a, w), pt(a, -w), pt(b, -w), pt(b, w),
               [(0, 0), (0, 1), (n * rate, 1), (n * rate, 0)], UP, div=(max(1, round(n * 2)), 1))


# ---------------------------------------------------------------- the boat

def boat(p, x, z, yaw=0, y=-0.5):
    """A small boat in the ferries' colours -- white hull, blue band, teak deck, a low white wheelhouse -- about
    3.8 tiles long and 1.5 across. yaw 0 puts the bow to the north, and y is the water it floats on.

    It's an open harbour launch rather than a shrunk ferry: the cabin is low and well aft, so from the street you
    see deck, seats and a mast, and it doesn't hide the quay behind it.
    """
    with p.at(x, y, z, yaw=yaw):
        _shadow(p, 0, 0, 2.3, 4.9, y=.015)
        _shadow(p, .15, .1, 1.8, 4.3, y=.018)
        # z, half width at the gunwale, half width at the waterline, sheer height
        secs = [(-1.95, .04, .02, .58), (-1.55, .42, .24, .50), (-.9, .68, .46, .44), (0, .75, .55, .42),
                (.9, .75, .56, .43), (1.5, .70, .53, .46), (1.80, .64, .50, .50)]
        for (z0, w0, b0, h0), (z1, w1, b1, h1) in zip(secs, secs[1:]):
            for s in (-1, 1):
                a = ((s * w0, h0, z0), (s * b0, -.10, z0), (s * b1, -.10, z1), (s * w1, h1, z1))
                uv = [(0, 0), (0, 1), (1, 1), (1, 0)]
                p.quad("cvp_hull", *(a if s > 0 else (a[3], a[2], a[1], a[0])),
                       uv if s > 0 else [uv[3], uv[2], uv[1], uv[0]], (s, .25, 0))
                g = ((s * w0, h0, z0), (s * w1, h1, z1), (s * (w1 - .13), h1 - .03, z1), (s * (w0 - .13), h0 - .03, z0))
                p.quad("cvp_wood", *(g if s > 0 else g[::-1]), [(0, 0), (1, 0), (1, .2), (0, .2)], UP)
                q = ((s * (w0 - .13), h0 - .03, z0), (s * (w0 - .13), .18, z0), (s * (w1 - .13), .18, z1), (s * (w1 - .13), h1 - .03, z1))
                p.quad("cvp_iron", *(q if s < 0 else (q[3], q[2], q[1], q[0])), [(0, 0), (0, 1), (1, 1), (1, 0)], (-s, .2, 0))
            p.quad("cvp_plank", (-(w0 - .12), .18, z0), (-(w1 - .12), .18, z1), ((w1 - .12), .18, z1),
                   ((w0 - .12), .18, z0), [(0, z0), (0, z1), (1.2, z1), (1.2, z0)], UP)
        z0, w0, b0, h0 = secs[-1]
        p.quad("cvp_hull", (-w0, h0, z0), (-b0, -.10, z0), (b0, -.10, z0), (w0, h0, z0),
               [(.2, 0), (.2, 1), (.8, 1), (.8, 0)], (0, .2, 1))
        p.box("cvp_wood", 1.34, .07, .14, y=h0 - .02, z=z0 - .05)
        p.box("cvp_cabside", .92, .60, 1.05, y=.24, z=.38, top="cvp_white")
        p.quad("cvp_cabfront", (.46, .84, -.16), (.46, .24, -.16), (-.46, .24, -.16), (-.46, .84, -.16),
               [(0, 0), (0, 1), (1, 1), (1, 0)], (0, .2, -1))
        p.box("cvp_blue", 1.04, .05, 1.17, y=.84, z=.38)
        p.box("cvp_white", .98, .06, 1.11, y=.89, z=.38)
        with p.at(.26, 0, .72):
            p.tube("cvp_iron", [(.085, .96), (.085, 1.16), (.105, 1.20)], n=8, rate=(.25, 1), smooth=False)
        timber(p, (0, .24, -1.15), (0, 1.65, -1.15), .035)
        timber(p, (-.34, 1.28, -1.15), (.34, 1.28, -1.15), .025)
        rope(p, (0, 1.62, -1.15), (0, .50, -1.88), sag=.02)
        rope(p, (0, 1.62, -1.15), (0, .98, -.18), sag=.02)
        p.box("cvp_wood", .95, .16, .45, y=.24, z=1.38)            # aft seat and a bow locker
        p.box("cvp_bench", 1.05, .08, .30, y=.42, z=1.35)
        p.box("cvp_wood", .70, .20, .50, y=.24, z=-1.25, top="cvp_plank")
        for s in (-1, 1):
            with p.at(s * .78, 0, .55):
                p.tube("cvp_iron", [(.07, .02), (.09, .10), (.09, .26), (.07, .33)], n=8, rate=(.25, 1), smooth=False)
            iron(p, (s * .58, .37, -1.38), (s * .58, .37, -1.16), .03)
            iron(p, (s * .60, .39, 1.52), (s * .60, .39, 1.72), .03)
