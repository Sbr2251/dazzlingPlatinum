"""The inside of Valley Windworks: a dark hangar built around one great turbine.

`hangar(defs, dressed=True)` draws the whole room on a baked-light `kit.Piece` and, while it draws, works out where people
can stand. The floor plan itself comes from `plan.py`: mesh decks and solid plate at heights 0, 3 and 5, a low catwalk that
runs over the pit and under a high one, and a glass control room at the north end. Collision lives in `build_inside.py`,
which reads `levels`, `blocked` and `code` off the finished piece.

The machines themselves are `machines.py`'s: its generator, consoles, cabinets, trusses, gantry lamps, crate
stacks, loading shutter, bolt holes and drag marks are placed here, and its animated fan prop (590) is placed by
`build_inside.py` at plan.FAN with `machines.fan_textures()` in the prop texture set. Plain stand-ins below cover
for any piece that file doesn't have yet, so the room always builds and its collision never changes shape.
"""
from __future__ import annotations

import math

import numpy as np

import kit
import plan

try:
    import machines
except ModuleNotFoundError as e:                     # the machines are another agent's file; stand-ins cover for them
    if e.name != "machines":
        raise
    machines = None

BLOCKED, FLOOR, MAT = 0x8000, 0x0000, 0x0065        # MAT is today's exit code in MAP_305, at the old warp tile (12, 16)
AMBER, COOL, WARM, PIT_LIGHT = (1.0, .62, .24), (.55, .72, 1.0), (1.0, .80, .54), (1.0, .55, .20)
WALL_X, NORTH_Z, SOUTH_Z, LOWER_Y = (0.4, 31.6), -1.6, 33.0, -6.0
DROPS = 1.25                                         # the engine blocks a step of 20 world units or more: 1.25 tiles


# ---------------------------------------------------------------------------------------------------------------- pictures
def _grid(h, w):
    return np.mgrid[:h, :w]


def _noise(r, h, w, cell):
    """Soft noise that repeats without a seam."""
    y, x = _grid(h, w)
    g = r.uniform(-1, 1, (max(1, h // cell), max(1, w // cell)))
    i, j, v, u = y // cell % g.shape[0], x // cell % g.shape[1], y % cell / cell, x % cell / cell
    v, u = v * v * (3 - 2 * v), u * u * (3 - 2 * u)
    a, b, c = np.roll(g, -1, 0), np.roll(g, -1, 1), np.roll(np.roll(g, -1, 0), -1, 1)
    return (g[i, j] * (1 - u) + b[i, j] * u) * (1 - v) + (a[i, j] * (1 - u) + c[i, j] * u) * v


def _idx(a, lo=1, hi=14):
    return np.clip(np.round(a), lo, hi).astype(int)


def _soft(alpha, shade=None):
    a = np.clip(np.round(np.asarray(alpha, float) * 31), 0, 31).astype(int)
    s = np.zeros(a.shape, int) if shade is None else np.clip(np.round(shade), 0, 7).astype(int)
    return a << 3 | s


def _mesh():
    """Diamond mesh, one texture to a tile. The bars are three texels across with a bright spine, so the holes stay wide
    enough to see the fan through and the pattern doesn't crawl when the camera moves."""
    y, x = _grid(64, 64)
    d = np.minimum(np.minimum((x + y) % 16, (-x - y) % 16), np.minimum((x - y) % 16, (y - x) % 16))
    return np.where(d == 0, 8, np.where(d == 1, 6, 0))


def _plate(r, tone=7.0, studs=True):
    y, x = _grid(64, 64)
    v = tone + _noise(r, 64, 64, 16) * 1.1 + _noise(r, 64, 64, 4) * .45 + ((x // 32 + y // 32) % 2) * .5
    if studs:                                        # raised studs, four to a tile, each catching light on one side
        d = np.hypot(x % 8 - 3.5, y % 8 - 3.5)
        v = np.where(d < 1.5, v + 2.4, np.where(d < 2.4, v - 1.6, v))
    v = np.where((x % 32 == 0) | (y % 32 == 0), 2.2, v)
    v = np.where((x % 32 == 1) | (y % 32 == 1), v + 1.4, v)
    for a in (4, 28, 36, 60):                        # bolts along every seam
        for b in range(4, 64, 8):
            v[a - 1:a + 1, b - 1:b + 1] = 3
            v[b - 1:b + 1, a - 1:a + 1] = 3
    return _idx(v, 1, 13)


def _corrugated(r, tone=7.4):
    y, x = _grid(64, 64)
    rib = np.cos((x % 8) / 8 * 2 * math.pi)          # four ribs to a tile
    v = tone + rib * 2.6 + _noise(r, 64, 64, 16) * .9 + _noise(r, 64, 64, 4) * .35
    v = np.where(y % 32 == 0, 2.4, np.where(y % 32 == 1, v + 1.6, v))
    v = np.where(x % 32 == 0, v - 2.4, v)
    v = np.where(((y % 32 == 3) | (y % 32 == 29)) & (x % 8 == 0), 3, v)
    for _ in range(12):                              # rust weeping from a seam
        a, b, n = r.randint(0, 63), r.choice((0, 32)), r.randint(5, 17)
        v[b:b + n, a:a + 2] -= 1.7
    return _idx(v, 1, 13)


def _panels(r, tone=6.4):
    """Pit wall and bulkheads: riveted steel panels with a rib across each one."""
    y, x = _grid(64, 64)
    v = tone + _noise(r, 64, 64, 16) * 1.2 + _noise(r, 64, 64, 4) * .5
    v = np.where((x % 16 == 0) | (y % 16 == 0), 2.2, v)
    v = np.where(y % 16 == 8, v + 2.2, np.where(y % 16 == 9, v - 1.8, v))
    v = np.where(((x % 16 == 2) | (x % 16 == 14)) & ((y % 16 == 2) | (y % 16 == 14)), 11, v)
    return _idx(v, 1, 12)


def _concrete(r):
    y, x = _grid(64, 64)
    v = 5.6 + _noise(r, 64, 64, 32) * 1.6 + _noise(r, 64, 64, 8) * .8 + _noise(r, 64, 64, 2) * .4
    v = np.where((x % 32 == 0) | (y % 32 == 0), v - 2.2, v)
    for _ in range(9):
        a, b, q = r.randint(4, 60), r.randint(4, 60), r.uniform(3, 9)
        v = np.where(np.hypot(x - a, y - b) < q, v - 1.4, v)
    return _idx(v, 1, 11)


def _crate(r):
    y, x = _grid(32, 32)
    v = 6.6 + _noise(r, 32, 32, 8) * 1.1 + ((y // 8) % 2) * .7
    m = np.minimum(np.minimum(x, 31 - x), np.minimum(y, 31 - y))
    v = np.where(m < 3, 4.2, np.where(m == 3, 2.4, v))
    v = np.where(np.abs(x - y) < 2.4, 4.6, v)       # the diagonal brace
    v = np.where((y >= 13) & (y < 19) & (x >= 9) & (x < 23), 10.5, v)          # a stencilled label
    v = np.where((y >= 15) & (y < 17) & (x >= 11) & (x < 21) & (x % 3 != 0), 3, v)
    return _idx(v, 1, 12)


def _panel(r):
    y, x = _grid(32, 32)
    v = 6.2 + _noise(r, 32, 32, 8) * .8
    v = np.where((x < 2) | (x > 29) | (y < 2) | (y > 29), 3.4, v)
    v = np.where((y >= 20) & (y < 29) & (x >= 4) & (x < 18) & (y % 2 == 0), 2.4, v)      # vents
    v = np.where((y >= 4) & (y < 13) & (x >= 4) & (x < 20), 2.0, v)
    for i, a in enumerate(range(5, 28, 4)):
        v[15:18, a:a + 2] = 13 if i % 3 else 11      # indicator lamps
    v[5:12, 22:28] = 4.5
    v[7:10, 24:26] = 12
    return _idx(v, 1, 14)


def _screen(k):
    """A console screen: a turbine readout whose trace moves. The one moving picture the room itself owns."""
    y, x = _grid(32, 32)
    v = np.where(((x % 8 == 0) | (y % 8 == 0)), 3.0, 1.6)
    v = np.where((x < 2) | (x > 29) | (y < 2) | (y > 29), 5, v)
    d = np.hypot(x - 9.5, y - 10.5)
    v = np.where(np.abs(d - 6.5) < 1.1, 9, v)
    for i in range(3):                               # the fan, turning in miniature
        a = k * .7 + i * 2 * math.pi / 3
        for t in np.linspace(0, 6.2, 24):
            v[int(round(10.5 + t * math.cos(a))), int(round(9.5 + t * math.sin(a)))] = 13
    trace = 23 + 3.2 * np.sin((x[0] + k * 4) * .55) + 1.4 * np.sin((x[0] - k * 3) * 1.3)
    for a in range(3, 29):
        b = int(round(trace[a]))
        v[max(2, b - 1):b + 1, a] = 11
    for i, a in enumerate(range(20, 29, 2)):
        v[18 - ((i * 3 + k * 2) % 12):18, a] = 8
    return _idx(v, 1, 14)


def _shutter(r):
    y, x = _grid(64, 32)
    v = 7.2 + 2.2 * np.cos((y % 6) / 6 * 2 * math.pi) + _noise(r, 64, 32, 8) * .7
    v = np.where(y % 6 == 5, 2.6, v)
    v = np.where((y >= 50) & (y < 56), np.where(((x + y) % 12) < 6, 12.5, 2.4), v)        # hazard band at the foot
    v = np.where((x < 2) | (x > 29), 3.4, v)
    return _idx(v, 1, 13)


def _mat():
    y, x = _grid(32, 32)
    v = np.full((32, 32), 3.0)
    v = np.where((y < 5) | (y > 26), np.where(((x + y) % 12) < 6, 12.0, 2.0), v)
    for k in range(2):                               # chevrons pointing out
        c = 9 + k * 9
        v = np.where((np.abs(y - c - np.abs(x - 15.5) * .55) < 2.0) & (y >= 5) & (y <= 26), 13, v)
    return _idx(v, 1, 14)


def _marks(kind):
    if kind == "bolts":
        """Four scorched holes in a square, and only that: the shape has to read before any detail does."""
        y, x = _grid(64, 64)
        v = np.zeros((64, 64), int)
        m = np.minimum(np.minimum(x, 63 - x), np.minimum(y, 63 - y))
        v = np.where((m >= 5) & (m <= 6), 6, v)      # the clean square the machine's foot left on the floor
        for a, b in ((15, 15), (48, 15), (15, 48), (48, 48)):
            q = np.hypot(x - a, y - b)
            v = np.where(q < 11, 5, v)               # scorch
            v = np.where(q < 7.5, 3, v)
            v = np.where(q < 5.0, 9, v)              # torn bright metal round the rim
            v = np.where(q < 3.4, 1, v)              # the hole itself
        return v
    y, x = _grid(16, 64)                             # drag grooves: two bright lines in dark scorch
    v = np.zeros((16, 64), int)
    for c in (4.5, 11.5):
        d = np.abs(y - c - 1.2 * np.sin(x / 64 * 5 + c))
        v = np.where(d < 2.6, 4, v)
        v = np.where(d < 1.1, 2, v)
        v = np.where(d < .55, 9, v)
    return np.where((x > 57) & (v > 0), 4, v)


def _grating(open_=False):
    """Orthogonal grating for the high level: a different pattern from the low mesh at any distance."""
    y, x = _grid(64, 64)
    step, bar = (32, 3) if open_ else (16, 4)
    v = np.zeros((64, 64), int)
    v = np.where((x % step < bar) | (y % step < bar), 7, v)
    v = np.where((x % step == 0) | (y % step == 0), 10, v)
    v = np.where((x % step == bar - 1) | (y % step == bar - 1), 4, v)
    return v


def _arrow():
    y, x = _grid(32, 32)
    v = np.zeros((32, 32), int)
    v = np.where((np.abs(x - 15.5) < 4.5) & (y > 13), 8, v)
    v = np.where((y <= 16) & (np.abs(x - 15.5) < y * .95 + 2), 8, v)
    return np.where((v > 0) & ((x + y) % 7 == 0), 5, v)      # worn paint


def _sign():
    y, x = _grid(32, 64)
    v = np.full((32, 64), 5)
    v = np.where((x < 3) | (x > 60) | (y < 3) | (y > 28), 2, v)
    v = np.where((np.abs(x - 16) < 3.5) & (y > 12) & (y < 27), 13, v)          # up arrow
    v = np.where((y >= 5) & (y <= 15) & (np.abs(x - 16) < (15 - y) * .9 + 2), 13, v)
    for a, b in ((30, 9), (30, 16), (30, 23)):                                    # lettering as lit bars
        v[b:b + 3, a:a + 26 - (b % 7)] = 12
    return v


def textures():
    """Structural textures for map_texture_set_087, with machines.py's own merged in when it has them."""
    r = np.random.RandomState(87)
    steel = "05070b 0c1018 151c28 1e2838 29364a 36465e 455872 566c86 6a82a0 8098b4 98aec4 b2c4d4 ccdae4 e4eef4 f6fafc ffffff"
    green = "04100c 0a2018 123024 1a4230 24563e 2e6c4c 38825a 449868 54ae78 6ac48c 86d6a4 a4e4bc c2eed0 e0f6e8 f4fbf4 ffffff"
    y, x = _grid(32, 32)
    ball = np.clip(1 - np.hypot(x - 15.5, y - 15.5) / 15.5, 0, 1)
    gy, gx = _grid(32, 64)
    glass = .07 + .22 * np.clip(1 - np.abs((gx + gy * 1.7) % 42 - 8) / 7, 0, 1) + .10 * (1 - gy / 32)
    haz_y, haz_x = _grid(16, 32)
    out = {
        "ww_i_mesh": kit.tex(_mesh(), "000000 141a24 222c3c 2e3c50 3c4c64 4a5c78 5a6e8c 6c82a2 8096b4 96acc6 aec2d6 c6d6e4 deeaf2 f0f6fa ffffff ffffff", "cut"),
        "ww_i_plate": kit.tex(_plate(r), green),
        "ww_i_floor": kit.tex(_plate(r, 6.2, studs=False), "06080e 0e1420 18202e 22303e 2e4050 3c5062 4a6274 5a7486 6c8698 8098aa 96acbc aec2ce c6d6de e0eaee f4f8fa ffffff"),
        "ww_i_wall": kit.tex(_corrugated(r), steel, two_sided=True),
        "ww_i_pit": kit.tex(_panels(r), steel, two_sided=True),
        "ww_i_concrete": kit.tex(_concrete(r), "050608 0c0e12 15181e 1e222a 282e38 343c48 424c5a 525e6e 647282 788696 8e9caa a6b4c0 c0ccd4 d8e0e6 f0f4f6 ffffff"),
        "ww_i_steel": kit.tex(_idx(5.4 + _noise(r, 32, 32, 8) * 1.2 + _noise(r, 32, 32, 2) * .5, 1, 11), steel, two_sided=True),
        "ww_i_white": kit.tex(_idx(10.6 + _noise(r, 32, 32, 8) * .8 - 4 * ((_grid(32, 32)[1] % 16 == 0)), 1, 14), steel, two_sided=True),
        "ww_i_hazard": kit.tex(_idx(np.where(((haz_x + haz_y) % 16) < 8, 12.0, 2.0) + _noise(r, 16, 32, 4) * .6, 1, 14),
                               "0a0602 181006 2a1c08 3e2a0c 563c10 705014 8a6418 a67a1e c29226 dcaa30 f0c040 fcd45a ffe27e fff0a8 fff8d0 ffffff", two_sided=True),
        "ww_i_edge": kit.tex(np.full((8, 8), 1), "000000 e09a34", lit=False, two_sided=True),
        "ww_i_lamp": kit.tex(_idx(np.where((_grid(16, 16)[1] < 2) | (_grid(16, 16)[1] > 13) | (_grid(16, 16)[0] < 2) | (_grid(16, 16)[0] > 13), 3, 13), 1, 14),
                             "0a0602 2a1c08 563c10 705014 8a6418 a67a1e c29226 dcaa30 f0c040 fcd45a ffe27e fff0a8 fff4c0 fff8d8 fffcee ffffff", lit=False, two_sided=True),
        "ww_i_crate": kit.tex(_crate(r), "0c0804 1c130a 2c2012 3e2e1a 524026 685432 806840 987e50 b09664 c6ae7e dac69a e8dcb6 f2ecd0 f8f4e2 fcfaf2 ffffff"),
        "ww_i_panel": kit.tex(_panel(r), "05080c 0e141c 18222e 22303e 2e4050 3c5062 4a6274 5a7486 6c8698 2e8a6e 3ec496 5ce8b4 f0c040 ffe27e fff0a8 ffffff"),
        "ww_i_screen": kit.tex(_screen(0), "020608 04141c 082430 0c3646 10505e 146a76 1a889a 22a8bc 2ec8d8 3ee2ea 6cf0f2 f0c040 fcd45a ffe27e fff0a8 ffffff",
                               lit=False, two_sided=True, frames=[_screen(k) for k in range(6)], ticks=7),
        "ww_i_shutter": kit.tex(_shutter(r), steel, two_sided=True),
        "ww_i_mat": kit.tex(_mat(), "060404 121010 201c1a 2e2824 3e3630 50463c 64584a 786a58 8a7a64 a08a6a b89a72 d0aa7a f0c040 ffe27e fff0a8 ffffff"),
        "ww_i_bolts": kit.tex(_marks("bolts"), "000000 0a0806 181210 2a2018 3e2e20 5a422a 7a5a36 9a7648 b4925e ccb07e e0cc9e f0e0bc f8eed4 fcf6e6 ffffff ffffff", "cut"),
        "ww_i_drag": kit.tex(_marks("drag"), "000000 0a0806 141210 201c18 2e2822 42382e 5a4c3e 746452 8e7e68 a89a82 c2b49c d8ccb4 eae0c8 f4eedc ffffff ffffff", "cut"),
        "ww_i_glass": kit.tex(_soft(glass, 3 + (1 - gy / 32) * 2), "2a4a66 3c6284 5280a2 6c9cbe 8ab6d2 aed0e2 d2e8f0 ffffff", "soft"),
        "ww_i_glow": kit.tex(_soft(ball ** 1.7 * .52, ball ** 3 * 4), "c46a14 e08a24 f0aa3c fcc65c ffe08e fff0c0 fff8e0 ffffff", "soft", lit=False),
        "ww_i_coolglow": kit.tex(_soft(ball ** 1.7 * .38, ball ** 3 * 4), "3c6a9a 528cbc 6caed4 8ec8e6 b4e0f2 d8f0fa f0f8fc ffffff", "soft", lit=False),
        "ww_i_shade": kit.tex(_soft(ball ** 1.2 * .66), "020304 " * 8, "soft"),
                "ww_i_darkplt": kit.tex(_plate(r, 5.2, studs=False), "05070b 0c1018 151c28 1e2838 29364a 36465e 455872 566c86 6a82a0 8098b4 98aec4 b2c4d4 ccdae4 e4eef4 f6fafc ffffff"),
        "ww_i_grate": kit.tex(_grating(), "000000 20201c 34322a 4a4638 625c4a 7a7260 948a74 aca088 c4b89e d8ccb2 e8dec4 f4ecd8 faf4e4 fcf8ec ffffff ffffff", "cut"),
        "ww_i_grate_o": kit.tex(_grating(True), "000000 20201c 34322a 4a4638 625c4a 7a7260 948a74 aca088 c4b89e d8ccb2 e8dec4 f4ecd8 faf4e4 fcf8ec ffffff ffffff", "cut"),
        "ww_i_kick": kit.tex(np.full((8, 8), 1), "000000 d06a18", two_sided=True),
        "ww_i_arrow": kit.tex(_arrow(), "000000 2a1c08 3e2a0c 563c10 705014 8a6418 a67a1e c29226 dcaa30 f0c040 fcd45a ffe27e fff0a8 fff8d0 ffffff ffffff", "cut"),
        "ww_i_day": kit.tex(_idx(np.where((_grid(16, 32)[1] % 8 < 2) | (_grid(16, 32)[0] < 2), 3, 11 - _grid(16, 32)[0] // 5), 1, 13),
                            "060a12 10202e 1a3244 24485e 30607a 3e7a96 5296b0 6cb0c4 8ec4d4 b2d8e2 d2eaee eaf4f2 f6fafa ffffff ffffff ffffff", lit=False, two_sided=True),
        "ww_i_sign": kit.tex(_sign(), "021008 063018 0a4a24 106434 168044 1e9c54 28b866 3ad47c 5ce894 86f4ac b0fac6 d4fde0 eafff0 f4fff6 ffffff ffffff", lit=False, two_sided=True),
        "ww_i_void": kit.tex(np.full((8, 8), 1), "000000 030507", two_sided=True),
        "ww_i_rust": kit.tex(_idx(6.0 + _noise(r, 32, 32, 8) * 1.6 + _noise(r, 32, 32, 2) * .7, 1, 12),
                             "100605 200d08 30140c 421c10 562614 6c3218 82401e 985026 b0622e c4783c d89150 e8ab6c f4c68e fbe0b8 fff2dc ffffff", two_sided=True),
        "ww_i_window": kit.tex(_idx(np.where((_grid(16, 32)[1] % 8 < 2) | (_grid(16, 32)[0] < 2) | (_grid(16, 32)[0] > 13), 2, 12 - _grid(16, 32)[0] // 4), 1, 14),
                               "0a0602 201206 3a2008 56300c 74420e 925612 b06c16 c88620 e0a02c f0b840 fcd45a ffe27e fff0a8 fff8d0 fffcee ffffff", lit=False, two_sided=True),
    }
    extra = machines.textures() if machines is not None and callable(getattr(machines, "textures", None)) else {}
    return {**out, **extra}                          # machines.py owns ww_i_screen and ww_i_lamp when it's there


def fan_prop():
    """The animated fan prop, once machines.py has written its model. Until then the room draws a static rotor."""
    if machines is None or not hasattr(machines, "PROP"):
        return None
    name = f"prop_model_{machines.PROP:03d}"
    if not (kit.ROOT / f"res/field/props/models/{name}.nsbmd").exists():
        return None
    fan = {k: {**t, "pal": [tuple(round(c * .82) for c in col) for col in t["pal"]]} for k, t in machines.fan_textures().items()}
    return {"id": machines.PROP, "name": f"{name}_nsbmd", "textures": fan}


def _has(name):
    return machines is not None and callable(getattr(machines, name, None))


# ---------------------------------------------------------------------------------------------------------------- the room
class Hangar(kit.Piece):
    """The hangar and its floor plan.

    levels[(x, z)] holds every height that tile can be stood on, which is two heights where the catwalks cross. Mesh and
    plate tiles count even when a machine blocks them, because the plate under a machine is what gives an object standing
    there the right height; `blocked` and `code` carry the permission instead."""

    def __init__(self, defs, dressed=True):
        super().__init__(defs, baked=True, ambient=(.108, .098, .132))
        self.dressed, self.levels, self.blocked, self.code, self.props = dressed, {}, set(), {}, []
        for _name, ((x0, z0, x1, z1), h, _kind) in plan.FLOORS.items():
            for x in range(x0, x1):
                for z in range(z0, z1):
                    self.levels.setdefault((x, z), []).append(float(h))
        self.stair_tiles = {}
        for (x0, z0, x1, z1), _axis, a, b in plan.STAIRS:
            for x in range(x0, x1):
                for z in range(z0, z1):
                    h = a + (b - a) * (z + .5 - z0) / (z1 - z0)
                    self.stair_tiles[x, z] = h
                    self.levels.setdefault((x, z), []).append(h)
        self.code[plan.IN["exit"]] = MAT

    def block(self, x, z):
        self.blocked.add((x, z))

    def height_at(self, x, z):
        return max(self.levels[(x, z)])

    # -- drawing helpers ---------------------------------------------------------------------------------------------------
    def beam(self, a, b, t=.10, mat="ww_i_steel", own=1.0, wide=None):
        """A steel member between two points."""
        d = tuple(b[i] - a[i] for i in range(3))
        ln = math.sqrt(sum(v * v for v in d))
        yaw, pitch = math.degrees(math.atan2(d[0], d[2])), -math.degrees(math.asin(max(-1, min(1, d[1] / ln))))
        with self.at(*((a[i] + b[i]) / 2 for i in range(3)), yaw=yaw, pitch=pitch):
            w, h, q, n = (wide or t) / 2, t / 2, ln / 2, max(1, round(ln / 7))
            self.quad(mat, (-w, h, -q), (-w, h, q), (w, h, q), (w, h, -q),
                      [(0, 0), (0, ln / 2), (.25, ln / 2), (.25, 0)], (0, 1, 0), (1, n), own)
            for x in (-w, w):
                self.quad(mat, (x, h, -q), (x, -h, -q), (x, -h, q), (x, h, q),
                          [(0, 0), (0, .25), (ln / 2, .25), (ln / 2, 0)], (1 if x > 0 else -1, 0, 0), (n, 1), own * .82)

    def column(self, x, z, y0, y1, r=.17, mat="ww_i_steel"):
        with self.at(x, 0, z):
            self.tube(mat, [(r * 1.5, y0), (r, y0 + .28), (r, y1 - .28), (r * 1.45, y1)], 8, rate=(.2, .4))

    def glow(self, x, y, z, s=1.5, mat="ww_i_glow"):
        h = s / 2
        self.quad(mat, (x - h, y + h * .82, z - h * .42), (x - h, y - h * .82, z + h * .42), (x + h, y - h * .82, z + h * .42), (x + h, y + h * .82, z - h * .42), n=(0, 0, 1))

    def contact(self, x, z, w, d, y):
        self.quad("ww_i_shade", (x - w / 2, y + .015, z - d / 2), (x - w / 2, y + .015, z + d / 2), (x + w / 2, y + .015, z + d / 2), (x + w / 2, y + .015, z - d / 2), n=(0, 1, 0))

    def wall_x(self, x0, x1, z, y0, y1, mat="ww_i_wall", face=1, rate=.5, own=1.0):
        """A wall across the room, face 1 looking south at the camera."""
        a, b = (x0, x1) if face > 0 else (x1, x0)
        n, m = max(1, round(abs(x1 - x0) / 2)), max(1, round((y1 - y0) / 2))
        self.quad(mat, (a, y1, z), (a, y0, z), (b, y0, z), (b, y1, z),
                  [(a * rate, -y1 * rate), (a * rate, -y0 * rate), (b * rate, -y0 * rate), (b * rate, -y1 * rate)], (0, 0, face), (n, m), own)

    def wall_z(self, x, z0, z1, y0, y1, mat="ww_i_wall", face=1, rate=.5, own=1.0):
        """A wall down the room, face 1 looking east."""
        a, b = (z1, z0) if face > 0 else (z0, z1)
        n, m = max(1, round(abs(z1 - z0) / 2)), max(1, round((y1 - y0) / 2))
        self.quad(mat, (x, y1, a), (x, y0, a), (x, y0, b), (x, y1, b),
                  [(a * rate, -y1 * rate), (a * rate, -y0 * rate), (b * rate, -y0 * rate), (b * rate, -y1 * rate)], (face, 0, 0), (n, m), own)

    def ring(self, cx, cz, r0, r1, y, mat, rate=1.0, n=48, own=1.0):
        for i in range(n):
            a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            p = lambda t, r: (cx + math.sin(t) * r, y, cz + math.cos(t) * r)  # noqa: E731
            self.quad(mat, p(a, r1), p(a, r0), p(b, r0), p(b, r1),
                      [(i * rate, 0), (i * rate, (r1 - r0) * rate), ((i + 1) * rate, (r1 - r0) * rate), ((i + 1) * rate, 0)], (0, 1, 0), own=own)

    def drum(self, cx, cz, r, y0, y1, mat="ww_i_pit", inside=True, n=44, own=1.0, rate=.16):
        for i in range(n):
            a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
            if inside:
                a, b = b, a
            p = lambda t, y: (cx + math.sin(t) * r, y, cz + math.cos(t) * r)  # noqa: E731
            k = lambda t: ((-1 if inside else 1) * math.sin(t), 0, (-1 if inside else 1) * math.cos(t))  # noqa: E731
            w = 2 * math.pi * r / n * rate
            self.quad(mat, p(a, y1), p(a, y0), p(b, y0), p(b, y1),
                      [(i * w, -y1 * rate), (i * w, -y0 * rate), ((i + 1) * w, -y0 * rate), ((i + 1) * w, -y1 * rate)],
                      [k(a), k(a), k(b), k(b)], (1, max(1, round((y1 - y0) / 2))), own)

    # -- floors, edges and rails -------------------------------------------------------------------------------------------
    def _connected(self, x, z, h, dx, dz):
        return any(abs(h - k) < DROPS for k in self.levels.get((x + dx, z + dz), ()))

    def _wants_rail(self, name, x, z, dx, dz):
        if name == "control_room":                  # walls and glass do that job
            return False
        if name == "service" and dz < 0:             # the bulkhead under the control room
            return False
        if (x, z) == plan.IN["exit"] and dz > 0:
            return False                             # the way out stays open
        return True

    def _perimeter(self):
        """Every deck edge that isn't a step to the next tile, merged into straight runs.

        An edge exists wherever the engine would refuse the step, so the rails can't disagree with the collision. That is
        also what gives the high catwalk a rail over the low one, and the low one none under it."""
        if getattr(self, "_edges", None) is not None:
            return self._edges
        runs, seen = {}, set()
        for name, ((x0, z0, x1, z1), h, kind) in plan.FLOORS.items():
            for x in range(x0, x1):
                for z in range(z0, z1):
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if self._connected(x, z, h, dx, dz) or (dx, dz, x, z, h) in seen:
                            continue
                        seen.add((dx, dz, x, z, h))
                        rail = self._wants_rail(name, x, z, dx, dz)
                        if dz:
                            key, at = ("x", z + (dz > 0), dz, float(h), kind, rail), x
                        else:
                            key, at = ("z", x + (dx > 0), dx, float(h), kind, rail), z
                        runs.setdefault(key, []).append(at)
        out = []
        for key, ats in runs.items():
            ats = sorted(set(ats))
            start = prev = ats[0]
            for at in ats[1:] + [None]:
                if at is None or at != prev + 1:
                    out.append((*key, start, prev + 1))
                    start = at
                prev = at if at is not None else prev
        split = []
        for axis, line, side, h, kind, rail, a, b in out:
            cuts = [a] + [c for c in (13, 18) if axis == "x" and h == 3 and line in (11, 13) and a < c < b] + [b]
            split += [(axis, line, side, h, kind, rail, u, v) for u, v in zip(cuts, cuts[1:])]
        self._edges = sorted(split, key=str)
        return self._edges

    def floors(self):
        """Each level gets its own floor, because a single mesh everywhere gave the eye no height to hold on to.

        The ground decks are solid dark plate with a mesh band beside the pit, the low catwalk stays open diamond
        mesh over the fan, and the high level uses a pale orthogonal grating. Its crossing span is more open again."""
        pieces = {
            "west_deck": [("dark", 4, 17, 9, 30), ("dark", 9, 26, 10, 30), ("mesh", 9, 17, 10, 26)],
            "east_deck": [("dark", 23, 17, 28, 30), ("dark", 22, 26, 23, 30), ("mesh", 22, 17, 23, 26)],
            "west_link": [("dark", 10, 26, 11, 28)], "east_link": [("dark", 21, 26, 22, 28)],
            "high_catwalk": [("grate", 10, 11, 13, 13), ("open", 13, 11, 18, 13), ("grate", 18, 11, 22, 13)],
        }
        mats = {"dark": "ww_i_darkplt", "mesh": "ww_i_mesh", "grate": "ww_i_grate", "open": "ww_i_grate_o"}
        for name, ((x0, z0, x1, z1), h, kind) in plan.FLOORS.items():
            todo = pieces.get(name) or [("mesh" if name == "low_catwalk" else "grate" if kind == "mesh" else "plate", x0, z0, x1, z1)]
            for what, a, b, c, d in todo:
                if what in mats:
                    self.flat(mats[what], a, b, c, d, h, rate=.5, div=(c - a, d - b), own=.75 if what in ("grate", "open") else 1.0)
                    if what in ("mesh", "grate"):
                        self._underframe(a, b, c, d, h)
                else:
                    self.flat("ww_i_floor" if name == "control_room" else "ww_i_plate", a, b, c, d, h, rate=.5, div=(c - a, d - b))
                if what in ("dark", "plate") and (h > 0 or name in ("bay", "service", "west_deck", "east_deck")):
                    self.quad("ww_i_pit", (a, h - .34, d), (a, h - .34, b), (c, h - .34, b), (c, h - .34, d),
                              [(a * .5, d * .5), (a * .5, b * .5), (c * .5, b * .5), (c * .5, d * .5)], (0, -1, 0),
                              (max(1, c - a), max(1, d - b)), .8)
        for axis, line, side, h, kind, rail, a, b in self._perimeter():
            self._edge(axis, line, side, h, kind, rail, a, b)

    def _underframe(self, x0, z0, x1, z1, h):
        """Beams under mesh, close enough to read through it and far enough apart not to close it."""
        for z in range(z0 + 3, z1, 3):
            self.beam((x0 + .06, h - .20, z), (x1 - .06, h - .20, z), .13, own=.75)
        for x in range(x0 + 2, x1, 3):
            self.beam((x, h - .32, z0 + .06), (x, h - .32, z1 - .06), .15, own=.65)

    def _edge(self, axis, line, side, h, kind, rail, a, b):
        p = (lambda t, y, o=0: (t, y, line + o)) if axis == "x" else (lambda t, y, o=0: (line + o, y, t))
        face = (0, 0, side) if axis == "x" else (side, 0, 0)
        thin = axis == "x" and h == 3 and line in (11, 13) and a >= 13 and b <= 18
        depth = .09 if thin else .30 if kind == "mesh" else .36
        n = max(1, b - a)
        self.quad("ww_i_steel", p(a, h), p(a, h - depth), p(b, h - depth), p(b, h),
                  [(a * .5, 0), (a * .5, depth * .5), (b * .5, depth * .5), (b * .5, 0)], face, (n, 1), .9)
        if h == 3 and axis == "x" and side > 0 and not thin:      # orange kick plate: the high level hangs in the air
            self.quad("ww_i_kick", p(a, h + .32), p(a, h), p(b, h), p(b, h + .32),
                      [(a, 0), (a, .3), (b, .3), (b, 0)], face, (n, 1), 1.05)
        if kind == "mesh":
            self.beam(p(a, h + .035, -side * .045), p(b, h + .035, -side * .045), .035 if thin else .07, mat="ww_i_edge", wide=.05 if thin else .09)
        else:
            self.beam(p(a, h + .025, -side * .05), p(b, h + .025, -side * .05), .05, mat="ww_i_hazard", wide=.10)
        if not rail:
            return
        o, top = -side * .10, h + (.52 if thin else .68)
        for t in range(a, b + 1):
            if t in (a, b) or (t - a) % 2 == 0:
                q = p(min(max(t, a + .07), b - .07), h, o)
                self.beam((q[0], h, q[2]), (q[0], top, q[2]), .05 if thin else .09, own=1.05)
        self.beam(p(a + .04, top, o), p(b - .04, top, o), .045 if thin else .085, own=1.2)
        if not thin:
            self.beam(p(a + .04, h + .37, o), p(b - .04, h + .37, o), .055, own=.95)

    def stairs(self):
        for (x0, z0, x1, z1), _axis, hi, lo in plan.STAIRS:
            n = (z1 - z0) * 3
            for i in range(n):
                z = z1 - (i + 1) * (z1 - z0) / n
                y = lo + (hi - lo) * (i + 1) / n
                self.flat("ww_i_plate", x0, z, x1, z + (z1 - z0) / n + .04, y, rate=.5, div=(4, 1))
                self.box("ww_i_steel", x1 - x0, (hi - lo) / n, .07, y - (hi - lo) / n, (x0 + x1) / 2, z + (z1 - z0) / n, own=.7)
                self.beam((x0, y + .03, z + (z1 - z0) / n), (x1, y + .03, z + (z1 - z0) / n), .055, mat="ww_i_edge", wide=.08)
            for x in (x0 + .08, x1 - .08):          # stringer, handrail and posts, following the slope
                self.beam((x, lo - .28, z1), (x, hi - .28, z0), .34, mat="ww_i_rust", wide=.10, own=1.0)
                self.beam((x, lo + .86, z1 - .1), (x, hi + .86, z0 + .1), .085, own=1.2)
                self.beam((x, lo + .48, z1 - .1), (x, hi + .48, z0 + .1), .055)
                for i in range(5):
                    t = i / 4
                    z, y = z1 - t * (z1 - z0), lo + t * (hi - lo)
                    self.box("ww_i_steel", .09, .86, .09, y, x, min(max(z, z0 + .1), z1 - .1))
            self.column((x0 + x1) / 2, (z0 + z1) / 2, LOWER_Y, (hi + lo) / 2 - .4, .20)

    # -- the shell ---------------------------------------------------------------------------------------------------------
    def shell(self):
        x0, x1 = WALL_X
        self.flat("ww_i_concrete", x0, NORTH_Z, x1, SOUTH_Z, LOWER_Y, rate=.25, div=(7, 8), own=.9)
        self.flat("ww_i_concrete", -12, -8, 44, 42, LOWER_Y - .12, rate=.25, div=(10, 9), own=.95)      # hall floor in shadow, well past any frame
        self.wall_x(x0, x1, NORTH_Z, LOWER_Y, 15.5, face=1)
        self.wall_z(x0, NORTH_Z, SOUTH_Z, LOWER_Y, 15.5, face=1)
        self.wall_z(x1, NORTH_Z, SOUTH_Z, LOWER_Y, 15.5, face=-1)
        for x in (x0, x1):                           # a darker wainscot where the decks meet the walls
            self.wall_z(x + (.06 if x == x0 else -.06), NORTH_Z, SOUTH_Z, LOWER_Y, -2.2, "ww_i_pit", 1 if x == x0 else -1, own=.75)
        self.wall_x(x0, x1, NORTH_Z + .06, LOWER_Y, -2.2, "ww_i_pit", 1, own=.75)
        # no south wall: the camera looks in over the open side, as it does in the Old Chateau
        bays = [1.0, 6.0, 11.0, 16.0, 21.0, 26.0, 31.0]
        for z in bays:                               # columns and cross bracing down both sides
            for x, s in ((x0 + .22, 1), (x1 - .22, -1)):
                self.box("ww_i_rust", .34, 21.5, .44, LOWER_Y, x, z, own=1.05)
                self.beam((x, 8.6, z), (x + s * 2.6, 11.2, z), .15)
        for a, b in zip(bays, bays[1:]):
            for x in (x0 + .16, x1 - .16):
                self.beam((x, 4.4, a), (x, 8.6, b), .11, own=.85)
                self.beam((x, 8.6, a), (x, 4.4, b), .11, own=.85)
                self.beam((x, 8.6, a), (x, 8.6, b), .13)
                self.beam((x, 4.4, a), (x, 4.4, b), .13)
        for x in (2.0, 6.5, 11.5, 16.0, 20.5, 25.5, 30.0):      # and across the north wall, above the control room
            self.box("ww_i_steel", .44, 21.5, .34, LOWER_Y, x, NORTH_Z + .22, own=1.05)
        for a, b in zip((2.0, 6.5, 11.5, 16.0, 20.5, 25.5), (6.5, 11.5, 16.0, 20.5, 25.5, 30.0)):
            self.beam((a, 8.8, NORTH_Z + .16), (b, 11.2, NORTH_Z + .16), .11, own=.85)
            self.beam((a, 11.2, NORTH_Z + .16), (b, 8.8, NORTH_Z + .16), .11, own=.85)

    def trusses(self):
        """Trusses down the sides and across the north end. None crosses the hall, because a lattice beam over the
        catwalks cuts straight across the player at every pitch the camera can use."""
        x0, x1 = WALL_X
        if _has("truss"):
            machines.truss(self, (x0 + .45, 11.6, -1.0), (x0 + .45, 11.6, 32.5))
            machines.truss(self, (x1 - .45, 11.6, 32.5), (x1 - .45, 11.6, -1.0))
            machines.truss(self, (x0 + .4, 12.2, -1.0), (x1 - .4, 12.2, -1.0))
        for z in (1.0, 6.0, 11.0, 16.0, 21.0, 26.0, 31.0):      # amber lamps on every column, aimed into the hall
            for x, s in ((x0 + .55, 1), (x1 - .55, -1)):
                self.box("ww_i_steel", .34, .16, .62, 8.9, x, z)
                self.box("ww_i_lamp", .12, .34, .5, 8.58, x + s * .18, z)
                self.glow(x + s * .8, 8.7, z, 2.4)

    # -- pit and fan -------------------------------------------------------------------------------------------------------
    def pit(self):
        cx, cz, floor, r = plan.PIT
        self.drum(cx, cz, r, floor, -.12, n=44, own=.78)
        self.ring(cx, cz, r - .06, r + .55, -.06, "ww_i_hazard", rate=2.2, n=44, own=1.0)
        self.ring(cx, cz, r + .55, r + .95, -.10, "ww_i_steel", rate=.3, n=44, own=.8)
        self.drum(cx, cz, r + .95, floor + 1.2, -.10, "ww_i_pit", inside=False, n=24, own=.55)      # the shaft's outside, in the dark
        for y in (-1.7, -4.4):                       # ribbed rings, so the depth has something to measure itself against
            self.ring(cx, cz, r - .42, r, y, "ww_i_steel", rate=.25, n=44, own=.9)
            self.drum(cx, cz, r - .42, y - .26, y, "ww_i_steel", n=44, own=.8)
        self.ring(cx, cz, 3.2, 3.65, floor + .03, "ww_i_steel", rate=.3, n=40, own=.85)      # drain rings on the pit floor
        self.ring(cx, cz, 6.0, 6.3, floor + .03, "ww_i_hazard", rate=2.0, n=48, own=.8)
        for i in range(12):                          # amber lamps around the wall: these are what you see through the mesh
            a = 2 * math.pi * (i + .5) / 12
            for y, s in ((-2.15, 1.8), (-5.0, 1.4)):
                if y < -4 and i % 2:
                    continue
                x, z = cx + math.sin(a) * (r - .18), cz + math.cos(a) * (r - .18)
                self.box("ww_i_lamp", .34, .34, .34, y - .17, x, z)
                self.glow(cx + math.sin(a) * (r - .8), y, cz + math.cos(a) * (r - .8), s)

    def fan(self):
        if fan_prop() is not None:
            return                                   # build_inside places the animated prop instead
        cx, cz, y, r = plan.FAN
        self.column(cx, cz, plan.PIT[2], y - .5, .62, "ww_i_pit")       # the nacelle post
        with self.at(cx, 0, cz):
            self.tube("ww_i_white", [(1.05, y - .75), (1.12, y - .25), (.92, y + .25), (.58, y + .72), (.18, y + 1.02), (.02, y + 1.12)], 18, rate=(.16, .4))
            self.tube("ww_i_hazard", [(1.15, y - .30), (1.15, y - .08)], 18, rate=(.5, .8))
        for i in range(3):
            a = math.radians(28 + i * 120)
            self._blade(cx, cz, y, r, a)

    def _blade(self, cx, cz, y, r, a):
        """One swept blade lying flat, thick at the root and thin at the tip, with a red-free amber tip band."""
        d, q = (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))
        steps = [(0.7, .62, .34), (1.8, .56, .26), (3.0, .46, .18), (4.2, .35, .12), (5.3, .24, .08), (6.1, .15, .055), (r, .05, .035)]
        def pt(s, side, up):
            sweep = .55 * (s / r) ** 2
            return (cx + d[0] * s + q[0] * (side + sweep), y + up + .16 * s / r, cz + d[1] * s + q[1] * (side + sweep))
        for (s0, w0, t0), (s1, w1, t1) in zip(steps, steps[1:]):
            mat = "ww_i_hazard" if s0 > 5.2 else "ww_i_white"
            self.quad(mat, pt(s0, -w0, t0), pt(s0, w0 * .72, t0 * .3), pt(s1, w1 * .72, t1 * .3), pt(s1, -w1, t1),
                      [(s0 * .3, 0), (s0 * .3, .5), (s1 * .3, .5), (s1 * .3, 0)], (0, 1, 0), (2, 1))
            self.quad("ww_i_white", pt(s0, w0 * .72, -t0), pt(s0, -w0, -t0 * .4), pt(s1, -w1, -t1 * .4), pt(s1, w1 * .72, -t1),
                      [(s0 * .3, 0), (s0 * .3, .5), (s1 * .3, .5), (s1 * .3, 0)], (0, -1, 0), (2, 1), .62)
            for side0, side1, u0, u1 in ((-w0, -w1, t0, t1), (w0 * .72, w1 * .72, t0 * .3, t1 * .3)):
                self.quad("ww_i_white", pt(s0, side0, u0), pt(s0, side0, -u0 - .02), pt(s1, side1, -u1 - .02), pt(s1, side1, u1),
                          [(s0 * .3, 0), (s0 * .3, .2), (s1 * .3, .2), (s1 * .3, 0)], (q[0], 0, q[1]), (2, 1), .85)

    def catwalks(self):
        """Trusses under both catwalks. The low one bridges the pit without a leg in it; the high one leaves headroom
        where it crosses the low one."""
        for x in (15.05, 16.95):
            self.beam((x, -.95, 11.2), (x, -.95, 24.8), .14, mat="ww_i_rust", own=1.1)
            for i in range(8):
                a, b = 11.2 + i * 1.7, 11.2 + (i + 1) * 1.7
                self.beam((x, -.18, a), (x, -.95, a), .09)
                self.beam((x, -.95, a), (x, -.18, b), .08, own=.9)
        for z in (11.05, 12.95):                     # no lattice between x 13 and 18, where people pass underneath
            self.beam((10.2, 2.12, z), (13.0, 2.12, z), .14, mat="ww_i_rust", own=1.1)
            self.beam((18.0, 2.12, z), (21.8, 2.12, z), .14, mat="ww_i_rust", own=1.1)
            self.beam((13.0, 2.55, z), (18.0, 2.55, z), .06, mat="ww_i_rust", own=1.0)
            for a in (10.2, 11.4, 12.6, 18.4, 19.6, 20.8):
                self.beam((a, 2.82, z), (a, 2.12, z), .09)
                self.beam((a, 2.12, z), (a + 1.1, 2.82, z), .08, own=.9)
        for x, z in ((10.4, 11.4), (10.4, 12.6), (21.6, 11.4), (21.6, 12.6)):
            self.column(x, z, LOWER_Y, 2.7, .20)

    def supports(self):
        legs = [(4.5, 18, 0), (4.5, 23, 0), (4.5, 29, 0), (9.5, 29, 0), (9.5, 23.5, 0), (27.5, 18, 0), (27.5, 23, 0), (27.5, 29, 0),
                (22.5, 29, 0), (22.5, 23.5, 0), (11.5, 29.5, 0), (20.5, 29.5, 0), (4.5, 9.5, 3), (4.5, 12.5, 3), (9.5, 9.5, 3),
                (27.5, 8.5, 3), (27.5, 12.5, 3), (22.5, 12.5, 3), (27.5, 3.5, 5), (27.5, 4.7, 5), (22.5, 4.7, 5)]
        for x, z, h in legs:
            self.column(x, z, LOWER_Y, h - .3, .19)
            for s in (-1, 1):
                self.beam((x, h - 1.5, z), (x + s * 1.1, h - .35, z), .08, mat="ww_i_rust", own=1.0)

    # -- control room and bulkheads ----------------------------------------------------------------------------------------
    def control_room(self):
        self.wall_x(9, 22, 8, LOWER_Y, 5, "ww_i_pit", face=1, own=.95)          # the bulkhead the service deck faces
        self.wall_z(9, 2, 8, 0, 5, "ww_i_pit", face=-1, own=.8)
        self.wall_z(22, 2, 8, 0, 5, "ww_i_pit", face=1, own=.8)
        self.wall_x(9, 22, 2, LOWER_Y, 5, "ww_i_pit", face=1, own=.6)
        # inside: north wall, west wall with its loading shutter, east wall with the only door
        self.wall_x(9, 22, 2, 5, 8.5, "ww_i_wall", face=1)
        self.wall_z(9, 2, 3.0, 5, 8.5, "ww_i_wall", face=1)          # a real opening at z 3..5
        self.wall_z(9, 5.0, 8, 5, 8.5, "ww_i_wall", face=1)
        self.wall_z(9, 3.0, 5.0, 7.55, 8.5, "ww_i_wall", face=1)
        self.wall_z(22, 2, 3.15, 5, 8.5, "ww_i_wall", face=-1)
        self.wall_z(22, 4.85, 8, 5, 8.5, "ww_i_wall", face=-1)
        self.wall_z(22, 3.15, 4.85, 7.25, 8.5, "ww_i_wall", face=-1)            # lintel over the door on the x 22 boundary, z 3..4
        for z in (3.15, 4.85):
            self.box("ww_i_steel", .18, 2.3, .18, 5, 22, z, own=1.2)
        self.beam((22, 7.3, 3.05), (22, 7.3, 4.95), .16, own=1.2)
        self.box("ww_i_lamp", .12, .18, .7, 7.45, 22.08, 4.0)
        self.flat("ww_i_hazard", 21.75, 3.15, 22.25, 4.85, 5.02, rate=2.0, div=(1, 3))
        with self.at(22.02, 5, 3.15, yaw=68):                                   # one leaf standing open against the landing
            self.quad("ww_i_panel", (0, 2.2, 0), (0, 0, 0), (.82, 0, 0), (.82, 2.2, 0), n=(0, 0, 1), div=(1, 2))
        self.beam((9, 8.55, 2), (22, 8.55, 2), .18, own=1.1)
        self.beam((9, 8.55, 2), (9, 8.55, 8), .18, own=1.1)
        self.beam((22, 8.55, 2), (22, 8.55, 8), .18, own=1.1)
        self.loading_dock()
        self.glass_front()

    def loading_dock(self):
        """The loading opening in the west wall, sold on the floor because the camera sees that wall edge-on.

        The shutter hangs half up over a real gap at z 3..5. Beyond it a platform stands in cold light, and a
        hazard threshold carries the opening into the room. Collision hasn't moved: (9, 4) stays walkable, and
        nothing west of x 9 has a floor plate."""
        # threshold plate and hazard stripes on the room's own floor
        self.flat("ww_i_darkplt", 8.95, 3.05, 10.05, 4.95, 5.035, rate=.5, div=(1, 2), own=1.25)
        self.flat("ww_i_hazard", 8.95, 3.05, 9.35, 4.95, 5.055, rate=2.0, div=(1, 3), own=1.15)
        self.flat("ww_i_hazard", 9.75, 3.05, 10.05, 4.95, 5.055, rate=2.0, div=(1, 3), own=1.15)
        for z in (3.05, 4.95):                       # guide rails the load would follow
            self.beam((5.6, 5.08, z), (10.0, 5.08, z), .07, mat="ww_i_rust", own=1.15)
        for z in (2.98, 5.02):                       # jambs
            self.box("ww_i_rust", .3, 2.65, .22, 5, 9.0, z, own=1.1)
        self.quad("ww_i_shutter", (9.08, 7.62, 5.0), (9.08, 6.55, 5.0), (9.08, 6.55, 3.0), (9.08, 7.62, 3.0),
                  [(0, 0), (0, .42), (1, .42), (1, 0)], (1, 0, 0), (2, 1), 1.15)      # rolled half up
        self.beam((9.1, 6.52, 2.95), (9.1, 6.52, 5.05), .13, mat="ww_i_hazard", wide=.16, own=1.1)
        with self.at(9.0, 0, 4.0, yaw=90, pitch=90):  # the drum it rolled into
            self.tube("ww_i_steel", [(.24, -1.05), (.24, 1.05)], 8, rate=(.3, .5))
        self.box("ww_i_lamp", .16, .2, .7, 7.78, 9.18, 4.0)
        self.glow(9.55, 7.85, 4.0, 1.7)
        # the platform outside, in cold light against a pale north backdrop
        self.flat("ww_i_darkplt", 5.2, 2.75, 9.0, 5.25, 4.98, rate=.5, div=(4, 3), own=1.2)
        self.flat("ww_i_hazard", 5.2, 4.95, 9.0, 5.25, 5.01, rate=2.0, div=(4, 1), own=1.1)
        self.wall_x(5.2, 9.0, 2.72, 4.98, 8.6, "ww_i_day", face=1, rate=.22)   # daylight beyond the dock
        for x in (5.6, 7.2, 8.7):
            self.column(x, 5.05, LOWER_Y, 4.7, .15)
        self.beam((5.2, 4.72, 5.25), (9.0, 4.72, 5.25), .18, mat="ww_i_rust", own=1.0)
        for x, z, yaw in ((6.2, 3.6, 12), (7.1, 3.4, -8), (6.5, 4.55, 30)):
            with self.at(x, 4.98, z, yaw=yaw):
                self.box("ww_i_crate", .85, .85, .85, own=.95)
        with self.at(6.25, 5.83, 3.55, yaw=-14, s=.75):
            self.box("ww_i_crate", .85, .85, .85, own=1.0)
        self.light(7.0, 7.4, 4.0, (.62, .78, 1.0), 8.5, 1.25)       # cold daylight spilling in
        self.light(9.6, 7.6, 4.0, WARM, 5.5, .8)

    def glass_front(self):
        """A knee-high sill and a clear glass rail, six tenths of a tile at its tallest.

        Nothing crosses in front of the room's south rows -- no beam, no frieze and no lamp strip -- because the
        control camera pulls back and looks south, and anything taller here swallows the player whole."""
        x0, x1 = 9.1, 21.9
        self.box("ww_i_steel", x1 - x0 + .3, .40, .42, 4.78, (x0 + x1) / 2, 8.08, own=1.1)      # sill, top at 5.18
        self.quad("ww_i_glass", (x0, 5.54, 8.02), (x0, 5.18, 8.16), (x1, 5.18, 8.16), (x1, 5.54, 8.02),
                  [(x0 * .25, 0), (x0 * .25, 1), (x1 * .25, 1), (x1 * .25, 0)], (0, .3, 1), (13, 1))
        for i in range(9):                           # slim posts, none of them in front of a console
            x = x0 + (x1 - x0) * i / 8
            self.beam((x, 5.14, 8.17), (x, 5.60, 8.01), .07, wide=.09, own=1.2)
        self.beam((x0 - .05, 5.59, 8.01), (x1 + .05, 5.59, 8.01), .07, mat="ww_i_rust", wide=.12, own=1.15)
        self.cabin_front()

    def cabin_front(self):
        """The wall hung over the hall: a dark base, a hazard band, recesses, lit windows, and corbels.

        The plinth and band do most of the reading from the pit, while the amber windows give the bulkhead a scale
        that a plain panel wall never had."""
        self.box("ww_i_void", 13.4, 6.4, .55, LOWER_Y, 15.5, 7.82, own=2.2)          # the base the cabin stands on
        self.wall_x(8.9, 22.1, 8.12, .38, .78, "ww_i_hazard", face=1, rate=1.4, own=1.05)
        self.box("ww_i_rust", 13.4, .18, .3, .78, 15.5, 8.05, own=1.1)
        self.box("ww_i_rust", 13.4, .22, .34, 4.42, 15.5, 8.08, own=1.1)             # the cabin's waist beam
        for x in (10.2, 12.7, 15.5, 18.3, 20.8):    # dark recesses between red-brown ribs
            self.quad("ww_i_void", (x - .95, 4.35, 8.07), (x - .95, 1.05, 8.07), (x + .95, 1.05, 8.07), (x + .95, 4.35, 8.07),
                      n=(0, 0, 1), own=2.6)
            self.box("ww_i_rust", .2, 3.6, .22, .95, x + 1.28, 8.1, own=1.1)
        self.box("ww_i_rust", .2, 3.6, .22, .95, 8.95, 8.1, own=1.1)
        for x in (12.7, 15.5, 18.3):                 # lit amber windows over gauges
            self.quad("ww_i_window", (x - .78, 4.05, 8.16), (x - .78, 3.15, 8.16), (x + .78, 3.15, 8.16), (x + .78, 4.05, 8.16), n=(0, 0, 1))
            self.glow(x, 3.6, 8.55, 2.2)
            self.quad("ww_i_screen", (x - .45, 2.75, 8.16), (x - .45, 1.95, 8.16), (x + .45, 1.95, 8.16), (x + .45, 2.75, 8.16), n=(0, 0, 1))
            self.box("ww_i_lamp", .18, .18, .12, 2.9, x + .7, 8.16)
        for x in (10.2, 20.8):                       # vents in the outer recesses
            self.quad("ww_i_pit", (x - .7, 3.9, 8.14), (x - .7, 1.4, 8.14), (x + .7, 1.4, 8.14), (x + .7, 3.9, 8.14),
                      [(x * .3, -1.2), (x * .3, -.4), ((x + 1.4) * .3, -.4), ((x + 1.4) * .3, -1.2)], (0, 0, 1), (2, 2), .7)
        for y, t in ((4.82, .12), (1.0, .09)):       # pipe runs, clear of the windows
            self.beam((9.2, y, 8.24), (21.8, y, 8.24), t, own=1.15)
        for x in (9.8, 12.2, 15.5, 18.8, 21.2):      # corbels carrying the cabin over the service deck
            self.beam((x, 2.4, 8.08), (x, 4.72, 8.85), .16, mat="ww_i_rust", wide=.2, own=1.1)
            self.box("ww_i_steel", .26, .3, .9, 4.62, x, 8.5, own=1.05)

    # -- stand-ins and dressing --------------------------------------------------------------------------------------------
    def generator(self, x, y, z, yaw=0, s=1.0):
        if _has("generator"):
            with self.at(x, y, z, yaw=yaw, s=s):
                machines.generator(self)
            return
        with self.at(x, y, z, yaw=yaw, s=s):
            self.contact(0, 0, 1.5, 1.3, 0)
            self.box("ww_i_steel", .94, .16, .78, 0, own=.8)
            self.box("ww_i_panel", .88, .92, .72, .16, front="ww_i_panel")
            with self.at(-.2, 0, -.1, yaw=90, pitch=90):
                self.tube("ww_i_steel", [(.26, -.3), (.30, 0), (.26, .3)], 10, rate=(.2, .5))
            self.box("ww_i_screen", .44, .34, .05, .66, .14, .39)
            self.box("ww_i_lamp", .14, .14, .14, 1.14, -.3, .2)
            for q in (-.28, 0, .28):
                self.beam((q, 1.08, -.3), (q, 1.34, -.52), .055)

    def console(self, x, y, z, yaw=180, w=2.4):
        """A console facing north into the room, its operator looking south through the glass."""
        if _has("console"):
            with self.at(x, y, z, yaw=yaw, s=.66):   # a seated desk: the full-height bank hid whoever used it
                machines.console(self, w * 1.45)
            return
        with self.at(x, y, z, yaw=yaw):
            self.contact(0, 0, 1.4, 1.2, 0)
            self.box("ww_i_steel", .96, .62, .62, 0, 0, -.08, own=.95)
            self.quad("ww_i_panel", (-.48, .92, -.38), (-.48, .62, .24), (.48, .62, .24), (.48, .92, -.38),
                      [(0, 0), (0, 1), (1, 1), (1, 0)], (0, .8, .6), (2, 1))
            self.quad("ww_i_screen", (-.40, 1.52, -.42), (-.40, .94, -.36), (.40, .94, -.36), (.40, 1.52, -.42), n=(0, .1, 1))
            self.box("ww_i_steel", .90, .66, .07, .90, 0, -.46, own=.8)
            self.glow(0, 1.22, -.1, 1.1, "ww_i_coolglow")

    def cage(self, x, y, z):
        if _has("cage"):
            with self.at(x, y, z):
                machines.cage(self)
            return
        self.contact(x, z, 1.3, 1.3, y)
        self.box("ww_i_steel", .92, .10, .92, y, x, z, own=.8)
        for a in (-.43, .43):
            for b in (-.43, .43):
                self.box("ww_i_steel", .07, 1.38, .07, y, x + a, z + b, own=1.1)
        for i in range(-2, 3):
            self.box("ww_i_steel", .035, 1.32, .035, y + .05, x + i * .17, z + .43)
            self.box("ww_i_steel", .035, 1.32, .035, y + .05, x + i * .17, z - .43)
            self.box("ww_i_steel", .035, 1.32, .035, y + .05, x + .43, z + i * .17)
        for q in (y + .68, y + 1.35):
            self.beam((x - .45, q, z + .43), (x + .45, q, z + .43), .055)
            self.beam((x - .45, q, z - .43), (x + .45, q, z - .43), .055)
            self.beam((x + .43, q, z - .45), (x + .43, q, z + .45), .055)
        self.box("ww_i_hazard", .3, .16, .04, y + .72, x, z + .47)

    def crates(self, x, z, h, yaw=0, stack=1):
        self.block(int(x), int(z))
        self.contact(x + .5, z + .5, 1.5, 1.5, h)
        with self.at(x + .5, h, z + .5, yaw=yaw):
            self.box("ww_i_crate", .92, .92, .92)
            if stack > 1:
                with self.at(.06, .92, -.04, yaw=14, s=.78):
                    self.box("ww_i_crate", .92, .92, .92)

    def barrels(self, x, z, h):
        self.block(x, z)
        self.contact(x + .5, z + .5, 1.4, 1.4, h)
        for a, b in ((.28, .3), (.72, .28), (.5, .72)):
            with self.at(x + a, h, z + b):
                self.tube("ww_i_pit", [(.21, 0), (.24, .12), (.24, .62), (.21, .78)], 10, rate=(.25, .6), cap="ww_i_steel")

    def story(self):
        """Something plain to look at on every story tile that needs it, and room to stand on the rest."""
        x, z = plan.IN["exit"]
        self.quad("ww_i_mat", (x - .08, .03, z - .05), (x - .08, .03, z + 1.1), (x + 1.08, .03, z + 1.1), (x + 1.08, .03, z - .05), n=(0, 1, 0))
        for q in (x - .55, x + 1.55):               # the doorway's posts, cut low where the camera looks in
            self.box("ww_i_steel", .24, 2.6, .3, 0, q, 30.35, own=1.1)
            self.box("ww_i_lamp", .16, .3, .1, 1.7, q, 30.16)
            self.glow(q, 1.85, 30.0, 1.5)
        self.flat("ww_i_hazard", x - .7, 29.92, x + 1.7, 30.12, .02, rate=2.0, div=(3, 1))
        self._wayfinding()
        x, z = plan.IN["bolt_holes"]                 # four scorched holes in a square, flat on the floor
        self.quad("ww_i_bolts", (x - .5, 5.03, z - .5), (x - .5, 5.03, z + 1.5), (x + 1.5, 5.03, z + 1.5), (x + 1.5, 5.03, z - .5),
                  n=(0, 1, 0), div=(2, 2), own=1.25)
        a, b = plan.IN["drag_marks"]                 # and the grooves running west from them to the shutter
        self.quad("ww_i_drag", (9.25, 5.02, b + .08), (9.25, 5.02, b + .92), (x + .35, 5.02, b + .92), (x + .35, 5.02, b + .08),
                  n=(0, 1, 0), div=(3, 1), own=1.2)
        for a in (11, 12):                           # the generator, hard against the north wall and clear of the
            for b in (2, 3):                         # girl at (10, 3) and of the row from the shutter to the door
                self.block(a, b)
        self.generator(11.8, 5, 3.0, s=.72 if _has("generator") else 1.6)
        x, z = plan.IN["cage"]
        self.block(x, z)
        self.cage(x + .5, 5, z + .5)
        for name in ("pc_west", "pc_east"):          # a console bank each, with room to stand in front of it
            x, z = plan.IN[name]
            for a in (x - 1, x, x + 1):
                self.block(a, z)
            self.console(x + .5, 5, z + .68)

    def _wayfinding(self):
        """Painted arrows from the mat to the west link and up the west deck, and a lit sign over the stairs."""
        def arrow(x, z, dx, dz, y=.03):
            # the picture points north; turn its corners to face the way the player should go
            pts = [(x - dx * b + dz * a, y, z - dz * b - dx * a)
                   for a, b in ((-.42, -.48), (-.42, .48), (.42, .48), (.42, -.48))]
            self.quad("ww_i_arrow", *pts, n=(0, 1, 0), own=1.3)
        for x in (14.2, 12.2, 10.5):
            arrow(x, 27.0, -1, 0)
        arrow(8.6, 26.5, -1, 0)
        for z in (24.5, 21.5, 18.6):
            arrow(7.5, z, 0, -1)
        arrow(6.0, 16.7, 0, -1, .10)
        self.beam((3.85, 3, 12.85), (3.85, 5.15, 12.85), .09, own=1.1)      # the stair's west post
        self.beam((3.85, 3.15, 12.85), (4.35, 3.15, 12.85), .07, own=1.0)    # tied back to the landing edge
        self.beam((1.75, 5.05, 12.85), (3.85, 5.05, 12.85), .07, own=1.1)
        self.box("ww_i_steel", 2.2, 1.0, .12, 4.05, 2.8, 12.85, own=1.05)    # wholly west of x 4, over the void
        self.quad("ww_i_sign", (1.78, 4.98, 12.93), (1.78, 4.12, 12.93), (3.82, 4.12, 12.93), (3.82, 4.98, 12.93), n=(0, 0, 1))
        self.glow(2.8, 4.55, 13.35, 1.8, "ww_i_coolglow")

    def dress(self):
        if self.dressed:
            for x in (14.6, 16.9, 19.0):        # control room's north wall: screens and cabinets, flat to the wall
                self.box("ww_i_steel", 1.9, 2.5, .18, 5, x, 2.12, own=.95)
                self.quad("ww_i_screen", (x - .8, 7.25, 2.23), (x - .8, 6.05, 2.23), (x + .8, 6.05, 2.23), (x + .8, 7.25, 2.23), n=(0, 0, 1))
                self.quad("ww_i_panel", (x - .8, 5.95, 2.23), (x - .8, 5.15, 2.23), (x + .8, 5.15, 2.23), (x + .8, 5.95, 2.23), n=(0, 0, 1))
            for z in (14, 20, 26):                   # and on the side walls, with cable runs between them
                for x, s in ((WALL_X[0] + .18, 1), (WALL_X[1] - .18, -1)):
                    self.box("ww_i_panel", .2, 2.2, 2.4, -.4, x, z)
                    self.beam((x + s * .1, 2.2, z - 3), (x + s * .1, 2.2, z + 3), .07)
                    self.beam((x + s * .1, 2.45, z - 3), (x + s * .1, 2.45, z + 3), .05)
        for x, z, h, stack in ((11, 25, 0, 2), (20, 25, 0, 1), (4, 28, 0, 1), (27, 28, 0, 1), (27, 3, 5, 1)):
            self.crates(x, z, h, yaw=(x * 7 + z * 13) % 24 - 12, stack=stack)
        for x, z, h in ((22, 18, 0), (12, 29, 0), (8, 18, 0)):
            self.barrels(x, z, h)
        for cx, cz, yaw, tiles in ((5.4, 20.6, 0, (4, 5, 6)), (26.4, 20.6, 180, (25, 26, 27))):
            for a in tiles:
                for b in (20, 21):
                    self.block(a, b)
            if _has("crate_stack"):
                with self.at(cx, 0, cz, yaw=yaw):
                    machines.crate_stack(self)
            else:
                self.crates(int(cx), 20, 0, stack=2)
        for x, z, h, yaw in ((4.5, 17.5, 0, 90), (27.5, 17.5, 0, -90), (4.5, 9.5, 3, 90), (27.5, 12.5, 3, -90), (27.5, 8.5, 3, -90)):
            self.block(int(x), int(z))
            if _has("gantry_lamp"):
                with self.at(x, h, z, yaw=yaw):
                    machines.gantry_lamp(self, 3.2)
            else:
                self.box("ww_i_steel", .16, 3.2, .16, h, x, z)
                self.box("ww_i_lamp", .5, .18, .5, h + 3.1, x, z)
                self.light(x, h + 3.0, z, AMBER, 9, 1.0)
        for x in (11, 20):                           # switch cabinets against the bulkhead
            self.block(x, 8)
            if _has("cabinet"):
                with self.at(x + .5, 0, 8.42):
                    machines.cabinet(self)
            else:
                self.generator(x + .5, 0, 8.45, s=.6)
        if self.dressed:
            for x in (6.5, 9.5, 22.5, 25.5):         # cable trays under the decks, in shadow
                self.beam((x, -1.3, 15), (x, -1.3, 29), .09, own=.6)
        self.block(20, 2)
        if _has("cabinet"):
            with self.at(20.4, 5, 2.42):
                machines.cabinet(self)

    def lamps(self):
        """Baked light first, then the lamps that explain it. Lights have no occlusion, so each one is kept short."""
        p = self
        for x, z in ((8, 11), (24, 11), (8, 21), (24, 21)):
            p.light(x, 8.8, z, COOL, 14, .5)         # a little cold fill from the trusses, so the amber reads as light
        for z in (1.0, 6.0, 11.0, 16.0, 21.0, 26.0, 31.0):
            for x in (2.2, 29.8):                    # the amber rows down both walls, as in the reference
                p.light(x, 8.4, z, AMBER, 11, .85)
        for x in (6, 11, 16, 21, 26):                # and along the north end
            p.light(x, 8.6, .5, AMBER, 11, .75)
        walkways = [(16, 3.4, z) for z in (13, 17, 21, 25)] + [(x, 6.6, 12) for x in (8, 13, 18, 23)] + \
            [(7, 3.4, 20), (7, 3.4, 26), (25, 3.4, 20), (25, 3.4, 26), (6, 4.6, 15), (6, 3.2, 17.5), (6, 6.2, 12), (25, 7.6, 6), (16, 3.6, 28), (16, 3.8, 9.5)]
        for x, y, z in walkways:                     # a pool of light wherever the player actually walks
            p.light(x, y, z, WARM, 6.5, 1.25 if x == 6 else 1.0)
        p.light(16, 3.2, 29.5, WARM, 7, .9)          # the doorway
        for x in (11.5, 15.5, 19.5):
            p.light(x, 8.0, 4.8, WARM, 8.5, 1.15)    # the control room, the warmest room in the building
        p.light(15.5, 3.4, 10.5, AMBER, 9, .9)        # spill from the cabin windows
        cx, cz, _floor, r = plan.PIT
        for i in range(8):                           # the pit glows amber from its own wall lamps
            a = 2 * math.pi * (i + .5) / 8
            p.light(cx + math.sin(a) * (r - 1.2), -2.0, cz + math.cos(a) * (r - 1.2), PIT_LIGHT, 8.5, .9)
        p.light(cx, -.6, cz, COOL, 10, .75)          # a cold shaft of work light onto the blades
        p.light(cx, -4.6, cz, PIT_LIGHT, 8, .65)
        edge_lamps = []
        for axis, line, side, h, kind, rail, a, b in self._perimeter():
            if kind != "mesh" or b - a < 3:
                continue
            for t in range(a + 1, b, 4):
                edge_lamps.append((t + .5, h, line - side * .18) if axis == "x" else (line - side * .18, h, t + .5))
        for x, h, z in edge_lamps:
            p.light(x, h + .75, z, AMBER, 5.0, .7)
        for x, h, z in edge_lamps:                   # small amber lamps along the mesh edges
            self.beam((x, h, z), (x, h + .62, z), .07)
            self.box("ww_i_lamp", .22, .16, .22, h + .62, x, z)
            self.glow(x, h + .72, z, 1.45)
        aisle = [(x, z) for x in (2.5, 29.5) for z in (4, 10, 16, 22, 28, 33)] + [(x, 34) for x in (8, 16, 24)] + [(13, 14), (19, 14)]
        for x, z in aisle:
            self.box("ww_i_lamp", .5, .22, .5, LOWER_Y + .05, x, z)
            self.glow(x, LOWER_Y + .35, z, 2.2)
            p.light(x, LOWER_Y + 1.4, z, PIT_LIGHT, 9, .9)


def hangar(defs, dressed=True):
    """The finished room: structure, story stand-ins, and dressing unless `dressed` is off."""
    p = Hangar(defs, dressed)
    p.shell()
    p.pit()
    p.fan()
    p.floors()
    p.stairs()
    p.catwalks()
    p.supports()
    p.control_room()
    if dressed:
        p.trusses()
    p.story()
    p.dress()                                        # crates and machines stay in the blockout: they are collision
    p.lamps()
    return p
