"""Mistral, the walk-on motor yacht in Canalave's north basin.

The side gate is on the same axis as the existing break between benches.
All dimensions are in world tiles. The field collision surface is one unit
above the visible mesh, as on the adjoining stone quay.
"""
from __future__ import annotations

import math

import build_canalave as bc
import nsbtx

DOORS = {(52, 698), (53, 698)}
DECK = .5
CENTER = 697.7
# From the flared stem to the swim platform, (station, half beam).
HULL = [(39.25, .025), (40.8, 1.12), (42.5, 1.98), (44.0, 2.38),
        (46, 2.42), (52, 2.42), (54, 2.42), (55.3, 2.34),
        (56.32, 1.88), (56.7, 1.32)]


def set_terrain(perms, grid, slopes):
    # Prevent water reflections beneath both the hull and the side deck.
    # A raised bridge cannot cast a ground-level reflection through its rail.
    for x in range(39, 58):
        perms[694 - 672][x - 32] = 0x8000
    for z in range(695, 701):
        for x in range(40, 57):
            perms[z - 672][x - 32] = 0x8000
    for x in range(44, 55):
        perms[27][x - 32] = 0
        grid[27][x - 32] = DECK + 1
    for x, z in DOORS:
        perms[z - 672][x - 32] = 0x006E
        grid[z - 672][x - 32] = DECK + 1
        for j in (28, 29, 30):
            perms[j][x - 32] = 0
            grid[j][x - 32] = None if j < 30 else 1.
    slopes.append(bc.sloped_z_plate(20., 28., 22., 30., DECK + 1., 1.))


def add_materials(atlas):
    """Small indexed marine finishes with continuous UVs around curved bands."""
    for k in ('textures', 'palettes'):
        atlas[k] = [item for item in atlas[k] if not item['name'].startswith('my_')]

    def tile(name, colors, sample, w=16, h=16):
        pixels = [1 + sample(x, y) for y in range(h) for x in range(w)]
        data = bytes(a + (b << 4) for a, b in zip(pixels[::2], pixels[1::2]))
        palette = [0] + [nsbtx.bgr555((n >> 16, n >> 8 & 255, n & 255)) for n in colors]
        atlas['textures'].append(dict(name=name, w=w, h=h, fmt=3, c0=0, data=data))
        atlas['palettes'].append(dict(name=name + '_pl', colors=palette + [0] * (16 - len(palette))))

    tile('my_pearl', [0xf8fcff, 0xe0edf8, 0xbcd0e0, 0x98afc8, 0x6888a8],
         lambda x, y: 0 if y <= 2 else 1 if y <= 9 else 2 if y <= 12 else 3 if y <= 14 else 4)
    tile('my_brass', [0xfff8c8, 0xffdc80, 0xe8a840, 0xa4602c],
         lambda x, y: [1, 0, 1, 1, 2, 2, 2, 3][y // 2])
    tile('my_blue', [0x0c1c38, 0x142c54, 0x1c4874, 0x305888],
         lambda x, y: 3 if y < 2 else 2 if y < 5 else 1 if y < 12 else 0)
    tile('my_teak', [0x8c5038, 0xc08050, 0xcc8850, 0xd89858, 0xeca868],
         lambda x, y: 0 if y % 4 == 0 else 4 if y % 4 == 1 else 1 + ((x // 21 + y // 4) % 3), 32)
    tile('my_green', [0x084838, 0x086850, 0x109068, 0x28b880, 0xffdc70],
         lambda x, y: 4 if y in (1, 14) else [2, 3, 2, 1, 0, 1, 2, 3][x // 2])

    def glass(x, y):
        if x in (0, 1, 31) or y in (0, 15):
            return 0
        if x == 2 or y == 14:
            return 4
        return (2 if y < 5 else 1 if y < 11 else 0) + (2 if (x + y) % 32 in (7, 11, 12, 13, 14) else 1)
    tile('my_glass', [0x081830, 0x102848, 0x184870, 0x286088, 0x4890a8], glass, 32)

    tile('my_shade', [0x78a0c0, 0xa0b8d0, 0xc0d8e8, 0xd8e8f8],
         lambda x, y: 3 if y < 2 else 2 if y < 9 else 1 if y < 13 else 0)
    tile('my_ruby', [0xf85840, 0xd83020, 0x982828],
         lambda x, y: 0 if y < 4 else 1 if y < 12 else 2)
    tile('my_sea', [0x205880, 0x206890, 0x408cb0, 0x78c0d8],
         lambda x, y: 3 if y > 12 and (x + 4 * (y // 2)) % 16 < 9 else y // 6)

    # Use a large compass rose above the door. A lettered nameplate would
    # become illegible in the low-resolution view from the opposite bank.
    def rose(x, y):
        x, y = abs(x - 15.5), abs(y - 15.5)
        if 9 < math.hypot(x, y) < 11:
            return 1
        if max(x, y) + 3 * min(x, y) < 15:
            return 3 if x < y else 2
        return 0
    tile('my_rose', [0x102040, 0xdc8840, 0xffc448, 0xfff0b8], rose, 32, 32)


def draw(asm, box, foam):
    q = asm.quad_world
    warm = dict(lights=0, fog=False, colors=[(255, 231, 170)] * 4, mat_key='my_sconce')
    def front(tex, x0, x1, y0, y1, z, **kw):
        q(tex, (x0, y1, z), (x0, y0, z), (x1, y0, z), (x1, y1, z), normal=(0, 0, 1), **kw)

    def ring(stations, y, inset=0, rake=0):
        # Horizontal sections use the same stations so successive skins meet.
        return [(x + rake * max(0, (45 - x) / 5), y, CENTER + side * (w - inset))
                for side in (1, -1) for x, w in (stations if side == 1 else stations[::-1])]

    def band(tex, a, b, skip_door=False):
        # Each glazing bay is one pane. Keep reflections upright around turns.
        for i, p in enumerate(a):
            j = (i + 1) % len(a)
            if skip_door and p[2] > CENTER and 51.6 <= p[0] <= 51.8 and 54.2 <= a[j][0] <= 54.4:
                continue
            dx, dz = a[j][0] - p[0], a[j][2] - p[2]
            span = math.hypot(dx, dz)
            n = max(1, round(span / 1.47)) if tex == 'my_glass' else 1
            q(tex, b[i], p, a[j], b[j], [(0, 0), (0, 1), (n, 1), (n, 0)],
              normal=(-dz / span, 0, dx / span))

    def lid(tex, shape):
        for i in range(len(shape) // 2 - 1):
            p = (shape[-1-i], shape[i], shape[i+1], shape[-2-i])
            q(tex, *p, [((x - 40) / 2, (z - 695) / 1.5) for x, y, z in p])

    def buoy(x, y, z, radius=.34):
        for i in range(16):
            def point(angle, r):
                t = math.pi * angle / 8
                return (x + r * math.cos(t), y + r * math.sin(t), z)
            q('my_pearl' if (i + 1) % 4 < 2 else 'my_ruby',
              point(i, radius), point(i, radius*.52), point(i+1, radius*.52),
              point(i+1, radius), normal=(0, 0, 1))

    def beacon(x, y, z):
        box('my_blue', x-.12, y, z-.12, x+.12, y+.1, z+.12)
        box('cn_lamp', x-.095, y+.1, z-.095, x+.095, y+.31, z+.095, **warm)
        box('my_brass', x-.12, y+.31, z-.12, x+.12, y+.38, z+.12)

    # The stem rakes aft towards the waterline. Narrow boot stripe, gold
    # rubbing strake and white gunwale follow the same pointed sheer.
    bottom = ring(HULL, -.59, rake=.95)
    last = bottom
    for tex, y, rake in [('my_blue', -.28, .67), ('my_brass', -.19, .59),
                         ('my_pearl', .27, .20), ('my_blue', .38, .12), ('my_pearl', DECK, 0)]:
        upper = ring(HULL, y, rake=rake)
        band(tex, last, upper)
        last = upper
    lid('my_teak', last)
    # A narrow shaded contact ring beneath the stationary hull, with wavelets
    # on the exposed side and transom. No wake while moored.
    shade = ring(HULL, -.46, inset=-.33, rake=.34)
    contact = ring(HULL, -.46, rake=.9)
    for i, p in enumerate(contact):
        j = (i + 1) % len(contact)
        span = math.dist(p, contact[j])
        q('my_sea', p, shade[i], shade[j], contact[j],
          [(0,0), (0,1), (span,1), (span,0)])
    foam([(x, z) for x, y, z in shade[:11]], width=.21, y=-.435)
    for x in (46.5, 47.6, 48.7, 49.8, 50.9):
        front('my_blue', x-.24, x+.24, -.10, .16, 700.15)
        front('cn_lamp', x-.15, x+.15, -.025, .09, 700.175, **warm)

    # Follow the taper of the bow and the curve around the swim platform.
    for start, stop in ((0, 3), (7, 19)):
        for i in range(start, stop+1):
            x, y, z = last[i]
            box('my_blue', x-.038, y, z-.038, x+.038, y+.43, z+.038)
            if i == stop and stop == 3:
                continue
            xx, _, zz = last[(i + 1) % len(last)]
            for h, material in ((.68, 'my_pearl'), (.94, 'my_brass')):
                q(material, (x, h, z), (x, h-.07, z), (xx, h-.07, zz), (xx, h, zz),
                  normal=(0,0,1))
    # Teal sun pads on the foredeck. Keep the walk to the side gate clear.
    for z in (696.79, 697.79):
        box('my_blue', 41.12, .50, z, 42.54, .62, z+.82)
        box('my_pearl', 41.09, .62, z-.03, 42.57, .76, z+.85)
        box('my_green', 42.03, .76, z+.05, 42.48, .91, z+.77)
    for x, z in ((40.8, 698.82), (42.75, 699.72), (55.3, 699.98), (56.3, 695.84)):
        beacon(x, .86, z)

    # Swept superstructure. Each upper deck is set back, with a projecting
    # cornice and an uninterrupted ribbon of raked wheelhouse windows.
    for x0, x1, w, y, height, setback in [
            (42.7, 55.76, 1.19, .50, 1.96, .72),
            (44.34, 54.2, 1.05, 2.46, 1.32, .76),
            (46.15, 52.83, .86, 3.78, 1.01, .54)]:
        stations = [(x0, w*.43), (x0+.56, w*.85), (x0+1.56, w),
                    *(([(51.70, w), (54.30, w)] if y == .50 else [])),
                    (x1-.65, w), (x1-.18, w*.8), (x1, w*.49)]
        base = ring(stations, y)
        lower = ring(stations, y + height*.23)
        upper = [(x + setback if x < x0 + 2 else x - .18 if x > x1 - .8 else x, y + height*.77, z)
                 for x, _, z in lower]
        band('my_pearl', base, lower, skip_door=(y == .50))
        band('my_glass', lower, upper, skip_door=(y == .50))
        # Short reflected bars of light at the top of selected saloon panes.
        # Preserve the dark glass between each reflection and the brass lip.
        glints = {42.7: (45.85, 47.6, 50.1, 50.95), 44.34: (46.96, 49.56, 52.15),
                  46.15: (48.67, 50.86)}
        for x in glints[x0]:
            front('cn_lamp', x-.22, x+.22, y + height*.59, y + height*.68,
                  CENTER + w + .028, **warm)

        rim = [(x, yy + .052, z) for x, yy, z in upper]
        band('my_brass', upper, rim)
        roof = [(x - .3 if x < x0 + 3 else x + .44, y + height,
                 z + math.copysign(.13, z - CENTER)) for x, _, z in upper]
        fascia = [(x, yy - .15, z) for x, yy, z in roof]
        band('my_shade', rim, fascia)
        band('my_pearl', fascia, roof)
        lid('my_pearl', roof)

    # Open recessed walk-in vestibule (x=51.70..54.30, z=698.05..698.94) so the
    # player walks cleanly into the foyer with wide shoulder clearance on both tiles.
    front('my_blue', 51.70, 54.30, .50, 2.18, 698.05)
    # Warm interior foyer accent panel on the recessed back wall.
    front('my_brass', 52.12, 53.88, .62, 1.98, 698.075)
    front('my_blue', 52.20, 53.80, .68, 1.92, 698.09)
    front('cn_lamp', 52.35, 53.65, 1.24, 1.78, 698.11, **warm)
    # Interior left/right alcove side walls.
    q('my_blue', (51.72, 2.18, 698.05), (51.72, .50, 698.05), (51.72, .50, 698.94), (51.72, 2.18, 698.94), normal=(1, 0, 0))
    q('my_blue', (54.28, 2.18, 698.94), (54.28, .50, 698.94), (54.28, .50, 698.05), (54.28, 2.18, 698.05), normal=(-1, 0, 0))
    # Emerald-and-gold welcome runner continuing from the deck into the open vestibule.
    for x0, x1, tex, dy in ((51.98, 52.10, 'my_brass', .04), (52.10, 53.90, 'my_green', .04), (53.90, 54.02, 'my_brass', .04)):
        q(tex, (x0, DECK+dy, 698.08), (x0, DECK+dy, 699.02), (x1, DECK+dy, 699.02), (x1, DECK+dy, 698.08), [(0, 0), (0, 1), (1, 1), (1, 0)])
    # Brass jambs, lit sconces, generous overhead lintel and nautical crest.
    for x in (51.70, 54.30):
        box('my_brass', x-.07, .5, 698.90, x+.07, 2.30, 699.015)
        box('my_blue', x-.14, .98, 698.96, x+.14, 1.64, 699.05)
        front('cn_lamp', x-.10, x+.10, 1.04, 1.58, 699.075, **warm)
    box('my_brass', 51.52, 2.18, 698.84, 54.48, 2.30, 699.08)
    box('my_blue', 52.60, 2.08, 698.96, 53.40, 2.78, 699.06)
    front('my_rose', 52.61, 53.39, 2.10, 2.76, 699.09, lights=0, fog=False)
    buoy(46.2, .72, 700.20, .36)
    buoy(54.85, .72, 700.20, .36)

    # Navigation lights and a pair of skylights on the wheelhouse. Offset
    # the flagstaff onto the aft terrace, clear of the rival's approach.
    for x in (47.51, 48.88):
        box('my_shade', x, 4.775, 697.18, x+1.1, 4.85, 698.22)
        box('my_glass', x+.09, 4.85, 697.27, x+1.01, 4.89, 698.13)
    box('my_blue', 50.86, 4.78, 697.34, 51.65, 4.98, 698.06)
    box('my_pearl', 51.02, 4.98, 697.53, 51.48, 5.26, 697.87)
    box('my_pearl', 50.59, 5.23, 697.55, 51.94, 5.35, 697.85)
    box('my_brass', 53.51, 3.77, 698.14, 53.62, 5.59, 698.26)
    front('my_green', 53.60, 54.7, 4.79, 5.49, 698.21)
    for a, b, c in ((5.49, 5.14, 5.53), (5.14, 4.79, 4.77)):
        q('my_green', (54.7,a,698.21), (54.7,b,698.21), (55.26,c,698.08),
          (55.26,c+.01,698.08), normal=(0,0,1))
    for x in (46.62, 52.9):
        beacon(x, 3.78, 698.41)

    # Split the low guard rail at the boarding gate. Keep the gap flush
    # with both edges of the sloping teak gangway and the quay break.
    for x0, x1 in ((44.0, 52), (54, 55.3)):
        for y, tex in ((.71, 'my_pearl'), (.92, 'my_brass')):
            box(tex, x0, y, 700.05, x1, y+.055, 700.12)
        n = math.ceil((x1 - x0) / 1.3)
        for i in range(n + 1):
            x = x0 + i * (x1 - x0) / n
            box('my_pearl', x-.035, .5, 700.05, x+.035, .96, 700.12)
    for x in (43.75, 55.12):
        box('my_pearl', x-.06, .5, 698.88, x+.06, .90, 699.96)
    for x0, x1, tex in [(52, 54, 'my_teak'), (52.35, 53.65, 'my_green'), (52.24, 52.35, 'my_brass'), (53.65, 53.76, 'my_brass')]:
        h = .025 if tex == 'my_teak' else .05
        q(tex, (x0, DECK+h, 700.12), (x0, h, 702), (x1, h, 702), (x1, DECK+h, 700.12),
          [(0, 0), (0, 2), (1, 2), (1, 0)])
    for x in (52., 54.):
        for h, depth, tex in ((.028,.2,'my_blue'), (.36,.06,'my_pearl'), (.68,.075,'my_brass')):
            for dx in (-.043,.043):
                q(tex, (x+dx, h+DECK, 700.12), (x+dx, h+DECK-depth, 700.12),
                  (x+dx, h-depth, 702), (x+dx, h, 702), normal=(1, 0, 0))
            q(tex, (x-.043, h+DECK, 700.12), (x-.043, h, 702), (x+.043, h, 702), (x+.043, h+DECK, 700.12))
        for z, y in ((700.12, DECK), (701.06, DECK/2), (702., 0)):
            box('my_pearl', x-.067, y, z-.067, x+.067, y+.7, z+.067)
            if z != 701.06:
                beacon(x, y+.7, z)
            else:
                box('my_brass', x-.08, y+.7, z-.08, x+.08, y+.78, z+.08)
