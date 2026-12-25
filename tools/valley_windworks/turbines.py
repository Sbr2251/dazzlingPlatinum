"""The turbines, their reflections and the bridges of Valley Windworks.

Props 439 and 440 are the same machine seen twice. 439 stands up: a tapering white mast, a nacelle and three
twisted blades. 440 lies flat on still water, soft and cool and fading away from the foot, and its rotor turns
in the surface because its mast node lays the whole model down before the shared animation spins the rotor.
Both keep the stock two-node shape (node 0 the mast, node 1 the rotor, drawn as its child), so the field needs
no new code to turn them.

The animation is prop_animation_025.nsbca, not 069. bm_anime_list gives 439 and 440 archive 25, while 69
belongs only to the steamship spiral (model 538); 25's one other user is model 146, a third Valley Windworks
turbine variant, and 146/439/440 are placed nowhere but map_data_036. The new animation therefore keeps two
nodes and takes each model's own mast transform and hub position (the BASE_T / BASE_R / BASE_S tags), which is
what lets one shared animation object stand one turbine up, lay its reflection down, and still load safely
against 146 when the prop set is read.

A turbine's origin sits at the mast's foot, with y 0 exactly on the ground and the rotor facing south (+z),
tipped back so the rotor still reads as a circle from a camera looking down at 45 to 60 degrees. That y 0 is
the stock prop convention, and it's one tile below what kit.Piece.model would write, because mesh_to_model adds
the chunk's ground line; the model builder here takes that tile back off. A prop record for a turbine whose
foot is at plan height h therefore wants y = (1 + h) * 16 world units, with any plan scale, and no rotation
(the field ignores a land prop's rotation altogether - MapPropManager_Render draws with an identity matrix).

Placing a reflection: put 440's origin on the water at the pool's north edge, on the mast's x, with the prop's
y at the water surface and the same scale as its turbine. The picture itself starts 0.03 above that surface,
runs south, and reaches 4.55 tiles at scale 1 (hub at 2.9, rotor radius 1.65), so at plan.POOL it wants
(13.0, 11.05, scale 1.0) and (21.0, 11.05, scale 0.8) and stays comfortably inside z 11..16. Its foot is the
mirror of the mast's foot; it starts at the shoreline rather than at z 9.5 because the grass between the mast
and the pool shouldn't carry a reflection.

The bridges are pieces for the land builder rather than props. They draw on a kit.Piece in plan tiles, using
the ww_t textures from land_textures(), which belong in the ground set.

Running this file writes props 439 and 440, animation 025 and the ww_t entries of prop_texture_set_004.
--check rebuilds everything in memory, compares it with what's shipped, and proves the animation's loop,
the reflection's flatness, the texture set's stock entries and every triangle budget.
"""
from __future__ import annotations

import math
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/valley_windworks"))
import kit  # noqa: E402
import plan  # noqa: E402

MODELS = ROOT / "res/field/props/models"
ANIMATION = ROOT / "res/field/props/animations/prop_animation_025.nsbca"
TEXSET = ROOT / "res/field/props/texture_sets/prop_texture_set_004.nsbtx"

FRAMES = 330                # one turn: the field advances a frame a tick and wraps 330 back to 0, so 5.5 seconds at 60 ticks
TILT = math.radians(24)     # the rotor's tip back from vertical, towards the camera's sky
HUB = (0.0, 7.0, 0.78)      # the standing rotor: mast height and how far south of the mast the blades turn
ROTOR = 3.4
MIRROR_HUB = (0.0, 0.03, 2.90)   # the reflected rotor, in world tiles on the water; the model stores it turned
MIRROR_ROTOR = 1.65


# ------------------------------------------------------------------------------------------------------------------ paint
# Sixteen colours for the solid pictures, eight for the soft ones. The whites stay cool: the field's light does the
# shading, so the paint only has to carry seams, bands and a little weather.
WHITE = "26303a 35424e 46545f 5a6a76 71828d 8a9aa4 a4b2ba bec9ce d3dde0 e4ebec f0f4f2 f9fbf8 ffffff 8fc3d4 5799b2 336e8c"
CONCRETE = "242826 323633 414641 525750 646860 777b70 8b8f81 a0a393 b4b7a6 c7c9b9 d9dbcc e8e9dc f4f4e9 6d7a6a 8a967f 3d4a42"
PLANK = "211a12 30251a 413325 554431 695640 7e6950 947c60 a98f70 bea37f d1b78f e0c9a2 ecdab6 f6e8ca 6f6a58 8d8672 4c4235"
TIMBER = "191410 261d15 342a1e 453829 584735 6b5842 7f6a50 947c60 a98f70 bea37f d1b78f e2cba3 f0ddb8 5c5546 7d7461 382f24"
STEEL = "232a31 303942 3f4a54 525e68 66737d 7c8a93 94a2aa acb8be c3cdd1 d7dfe1 e7edee f2f6f5 ffffff 7fa8ba 4d7990 2c546e"
MIRROR = "102633 17384a 245066 356b84 5d8aa0 8db2c2 c2d9e2 e9f2f3"      # soft: dark water through to a milky white


def _noise(r, h, w, cell):
    """Soft noise that wraps, so a repeating texture has no seam."""
    y, x = np.mgrid[:h, :w]
    g = r.uniform(-1, 1, (max(1, h // cell), max(1, w // cell)))
    i, j, v, u = y // cell % g.shape[0], x // cell % g.shape[1], y % cell / cell, x % cell / cell
    v, u = v * v * (3 - 2 * v), u * u * (3 - 2 * u)
    a, b, c = np.roll(g, -1, 0), np.roll(g, -1, 1), np.roll(np.roll(g, -1, 0), -1, 1)
    return (g[i, j] * (1 - u) + b[i, j] * u) * (1 - v) + (a[i, j] * (1 - u) + c[i, j] * u) * v


def _idx(a, lo=0, hi=12):
    return np.clip(np.round(a), lo, hi).astype(int)


def _soft(colour, alpha):
    """kit.tex's soft form: a colour number plus eight times an alpha of 0..31."""
    return np.clip(colour, 0, 7).astype(int) + 8 * np.clip(np.round(alpha), 0, 31).astype(int)


def _mast(r):
    """The mast, from the top of the picture (v 0) to the foot: flange rings where the sections bolt together and
    one light blue band low down, which is the old turbine's colour kept in a quieter voice."""
    h, w = 128, 64
    y, x = np.mgrid[:h, :w]
    v = 10.6 + _noise(r, h, w, 32) * .45 + _noise(r, h, w, 8) * .30
    v += np.repeat(r.uniform(-.35, .35, (1, w // 4)), 4, axis=1)          # faint rain streaks running down
    img = _idx(v, 6, 11)
    for at in (36, 81):                                                     # y 5.0 and y 2.6: the section flanges
        img[at:at + 2] = 8
        img[at + 2] = 6
        img[at - 1] = 11
        img[at:at + 2, x[0] % 8 < 2] = 5                                   # the bolts
    band = (y >= 98) & (y < 108)                                            # y 1.15..1.59
    img = np.where(band, 13, img)
    img = np.where((y >= 99) & (y < 101), 14, img)
    img = np.where((y >= 105) & (y < 107), 14, img)
    img[124:] = _idx(v[124:] - 2.2, 4, 9)                                   # splash and grass stain at the foot
    return img


def _blade(r):
    """A blade with its tip at the top of the picture. The pale blue tip is what lets the eye follow the turning
    without the rotor ever needing to be a blur."""
    h, w = 128, 32
    y, x = np.mgrid[:h, :w]
    v = 10.8 + _noise(r, h, w, 32) * .4 + _noise(r, h, w, 8) * .25
    img = _idx(v, 7, 11)
    img[:, 5:8] = 11                                                        # the ridge catches the light
    img[:, 8:15] = _idx(v[:, 8:15] - 1.1, 6, 10)                           # and the trailing half falls away
    img[:, 18:] = _idx(v[:, 18:] - 2.2, 5, 9)                              # the underside, in its own shade
    img = np.where(y < 13, 13, img)
    img = np.where(y < 4, 14, img)
    img = np.where((y >= 13) & (y < 15), 14, img)
    img[:, 0] = 15                                                          # the leading edge's hard coat
    img = np.where((x == 17) & (y > 20), _idx(v - 2, 5, 9), img)            # the shell seam along the trailing half
    img[112:] = _idx(v[112:] - 1.6, 5, 10)                                  # the root, in the hub's shadow
    return img


def _body(r):
    """Nacelle and hub: white panels, a radiator towards the tail and fasteners along the seams. u runs round the
    body, v from its front to its back."""
    h, w = 32, 64
    y, x = np.mgrid[:h, :w]
    v = 10.5 + _noise(r, h, w, 16) * .5 + _noise(r, h, w, 4) * .25
    img = _idx(v, 6, 11)
    img = np.where(x % 16 == 0, 6, img)                                     # panel seams
    img = np.where((y % 8 == 0) & (y > 0), _idx(v - 1.5, 5, 10), img)
    vent = (y >= 23) & (y < 30) & (x % 16 > 1) & (x % 16 < 15)
    img = np.where(vent, np.where(y % 2 == 0, 2, 5), img)                   # the radiator louvres
    img = np.where((y == 22) | (y == 30), 4, img)
    img[:2] = 8
    return img


def _door(r):
    """The little service door, with the vent and the handle that make the mast's scale read."""
    h, w = 32, 16
    y, x = np.mgrid[:h, :w]
    img = np.full((h, w), 7)
    img[1:-1, 1:-1] = 9
    img[2:-2, 2:-2] = _idx(6.8 + _noise(r, h, w, 8)[2:-2, 2:-2] * .5, 5, 8)
    img[0], img[-1], img[:, 0], img[:, -1] = 2, 2, 2, 2
    img[4:10, 4:12] = np.where(y[4:10, 4:12] % 2 == 0, 2, 5)                # vent
    img[12:16, 5:11] = 14                                                   # the blue plate
    img[13:15, 6:10] = 13
    img[17:23, 12] = 1                                                      # handle
    img[18:22, 11] = 3
    img[27:] = 5
    return img


def _foot(r):
    h, w = 32, 64
    v = 7.6 + _noise(r, h, w, 16) * 1.1 + _noise(r, h, w, 4) * .7
    img = _idx(v, 3, 10)
    img = np.where(np.mgrid[:h, :w][1] % 16 == 0, 4, img)                   # shuttering joints
    img[:3] = _idx(v[:3] + 1.2, 5, 11)
    img[26:] = _idx(v[26:] - 2.4, 2, 8)                                     # damp where it meets the turf
    return img


def _pad(r):
    """The concrete pad from above, with the mast's bolt circle in the middle."""
    h = w = 32
    y, x = np.mgrid[:h, :w]
    d = np.hypot(x - 15.5, y - 15.5) / 16
    v = 8.2 + _noise(r, h, w, 8) * 1.0 + _noise(r, h, w, 4) * .5 - d * .8
    img = _idx(v, 4, 11)
    img = np.where(np.abs(d - .82) < .025, 5, img)                          # the poured ring
    img = np.where(np.abs(d - .44) < .035, 6, img)
    a = np.arctan2(y - 15.5, x - 15.5)
    img = np.where((np.abs(d - .44) < .07) & (np.cos(a * 12) > .82), 2, img)
    img = np.where(d < .36, 7, img)
    return img


def _mirror(r, blade=False):
    """The reflected turbine's paint. u runs across a strip and v away from the foot (or out along a blade), and
    the alpha carries the shape: a dark cool core, a milky edge where the white paint answers, ripples cutting
    across it, and less of it the further it gets from the mast."""
    h, w = 128, 32
    y, x = np.mgrid[:h, :w]
    across = np.abs(x - (w - 1) / 2) / (w / 2)                              # 0 in the middle, 1 at the strip's edge
    along = y / (h - 1)                                                     # 0 at the far end, 1 at the foot or root
    edge = np.clip((1 - across) / .38, 0, 1) ** .7
    wob = _noise(r, h, w, 16)
    ripple = .88 + .14 * np.sin(y * .9 + 2.4 * wob) + _noise(r, h, w, 8) * .08
    near = .62 + .38 * along ** 1.2 if not blade else .58 + .42 * along
    alpha = 16.5 * edge * near * np.clip(ripple, .65, 1.05)
    alpha = np.where(np.sin(y * .9 + 2.4 * wob) < -.94, alpha * .55, alpha)   # a ripple breaks it
    colour = np.where(across < .46, 2, np.where(across < .74, 3, 5))
    colour = np.where((across >= .74) & (_noise(r, h, w, 8) > .25), 6, colour)
    colour = np.where(across < .18, 1, colour)
    if not blade:                                                           # the blue band, remembered faintly
        colour = np.where((along > .78) & (along < .86) & (across < .8), 3, colour)
    return _soft(colour, alpha)


def prop_textures():
    """The ww_t pictures for props 439 and 440, appended to prop_texture_set_004."""
    r = np.random.RandomState(439)
    return {
        "ww_tmast": kit.tex(_mast(r), WHITE),
        "ww_tblade": kit.tex(_blade(r), WHITE),
        "ww_tbody": kit.tex(_body(r), WHITE),
        "ww_tdoor": kit.tex(_door(r), WHITE),
        "ww_tfoot": kit.tex(_foot(r), CONCRETE),
        "ww_tpad": kit.tex(_pad(r), CONCRETE),
        "ww_tmirr": kit.tex(_mirror(r), MIRROR, kind="soft"),
        "ww_tmirrb": kit.tex(_mirror(r, blade=True), MIRROR, kind="soft"),
    }


def _planks(r):
    """Weathered decking. u runs the way you walk (two tiles to the picture) and each plank lies across it, with
    its own tone, grain along its length, nails over the stringers and grey where the weather has had it."""
    h = w = 64
    y, x = np.mgrid[:h, :w]
    plank = x // 16
    tones = r.uniform(-.9, .9, 4)
    grey = r.uniform(0, 1, 4)
    grain = np.repeat(r.uniform(-1, 1, (h // 2, w)), 2, axis=0) * .35 + _noise(r, h, w, 16) * .7
    v = 7.4 + tones[plank] + grain + .5 * np.sin(x * 1.4 + 3 * _noise(r, h, w, 32))
    img = _idx(v, 2, 11)
    img = np.where((grey[plank] > .62) & (_noise(r, h, w, 16) > .48), np.where(v > 7.5, 14, 13), img)
    img = np.where(x % 16 == 0, 1, np.where(x % 16 == 1, _idx(v + 1.2, 3, 12), img))
    img = np.where(x % 16 == 15, _idx(v - 1.6, 1, 9), img)
    joint = (plank * 23 + 11) % 64                                          # where each plank's two boards meet
    img = np.where(y == joint, 2, img)
    img = np.where((x % 16 == 8) & ((y == 6) | (y == 57) | (y == 31)), 0, img)
    for _ in range(7):                                                     # splits
        a, b, n = r.randint(0, w), r.randint(0, h - 12), r.randint(5, 12)
        img[b:b + n, a] = 2
    return img


def _timber(r):
    h = w = 32
    y, x = np.mgrid[:h, :w]
    v = 6.2 + _noise(r, h, w, 16) * .8 + np.repeat(r.uniform(-.7, .7, (h, w // 8)), 8, axis=1)
    v += .7 * np.sin(y * 1.1 + 2.2 * _noise(r, h, w, 16))
    img = _idx(v, 1, 10)
    img = np.where(_noise(r, h, w, 16) > .72, 14, img)                      # silvered patches
    img[0], img[-1] = 2, 2
    return img


def _steel(r):
    h = w = 32
    y, x = np.mgrid[:h, :w]
    v = 9.6 + _noise(r, h, w, 16) * .6 + _noise(r, h, w, 4) * .3
    img = _idx(v, 5, 11)
    img = np.where((y == 2) | (y == 29), _idx(v - 2.4, 3, 8), img)
    img = np.where(((y == 5) | (y == 26)) & (x % 8 == 4), 4, img)           # rivets
    img = np.where(((y == 4) | (y == 25)) & (x % 8 == 4), 11, img)
    img = np.where(x % 16 == 0, _idx(v - 1.6, 4, 9), img)
    return img


def _deck(r):
    """The steel bridge's deck: pale plates with a grip pattern and a worn line down the middle."""
    h, w = 32, 64
    y, x = np.mgrid[:h, :w]
    v = 9.2 + _noise(r, h, w, 16) * .7 + _noise(r, h, w, 4) * .35
    img = _idx(v, 5, 11)
    img = np.where((x % 4 == 0) & (y % 4 == (x // 4) % 2 * 2), _idx(v - 2.2, 3, 8), img)
    img = np.where(x % 32 == 0, 4, img)                                     # plate joints
    img = np.where((y == 1) | (y == 30), 5, img)
    img = np.where(np.abs(y - 15.5) < 3, _idx(v + .9, 6, 12), img)          # polished by boots
    img = np.where((np.abs(y - 15.5) < 1) & (x % 16 < 7), 14, img)          # and a faded blue line along it
    return img


def _truss(r):
    """One bay of the footbridge's truss, cut out so the gully shows through it: a pair of diagonals meeting a
    vertical, painted with a lit top edge so the flat panel still reads as steel bars."""
    h, w = 32, 64
    y, x = np.mgrid[:h, :w].astype(float)
    img = np.zeros((h, w), dtype=int)                                       # 0 is the hole
    bars = [((2, 30), (32, 2)), ((62, 30), (32, 2)), ((32, 30), (32, 2)), ((2, 30), (2, 2)), ((62, 30), (62, 2))]
    for (ax, ay), (bx, by) in bars:
        d = np.abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / math.hypot(bx - ax, by - ay)
        along = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
        wide = 3.4 if ax == bx else 2.9
        inside = (d < wide) & (along > -.04) & (along < 1.04)
        middle = ay + (by - ay) * np.clip(along, 0, 1)
        img = np.where(inside, np.where(d < wide - 1.6, 9, 6), img)
        img = np.where(inside & (y < middle - 1.2), 11, img)
        img = np.where(inside & (y > middle + 1.8), 4, img)
    for cx, cy in ((2, 30), (32, 2), (62, 30), (32, 30)):                    # gussets where the bars meet
        d = np.hypot(x - cx, y - cy)
        img = np.where(d < 5.5, np.where(d < 4, 8, 5), img)
        img = np.where(d < 1.6, 3, img)
    return img


def _refl_bridge(r):
    """A bridge mirrored in water: u along the span, v away from it. The girder is the dark band, the truss only
    survives as smudges, and the whole thing breaks up as it reaches towards the camera."""
    h, w = 32, 64
    y, x = np.mgrid[:h, :w]
    away = y / (h - 1)                                                      # v 0 is under the bridge
    smudge = .55 + .45 * np.cos(x / w * math.pi * 4) ** 2
    wob = _noise(r, h, w, 8)
    band = np.exp(-((away - .10 - .05 * wob) / .13) ** 2)
    streak = np.exp(-away * 2.2) * smudge * (.7 + .3 * _noise(r, h, w, 4))
    ripple = np.clip(.82 + .30 * np.sin(y * 1.7 + 3 * wob), .45, 1.1)
    alpha = 16 * np.clip(band + .62 * streak, 0, 1.15) * ripple * (1 - away ** 2 * .55)
    colour = np.where(band > .55, 1, np.where(streak > .42, 2, 3))
    colour = np.where(_noise(r, h, w, 8) > .62, 5, colour)
    return _soft(colour, alpha)


def _refl_bank(r):
    """A bank or a cliff foot mirrored: a scalloped dark shelf that thins into the water."""
    h, w = 16, 64
    y, x = np.mgrid[:h, :w]
    edge = 2.5 + 3.2 * (.5 + .5 * _noise(r, h, w, 16)[0]) + 1.2 * np.sin(x[0] / w * math.pi * 6)
    d = np.clip((y - edge) / 10, 0, 1)
    alpha = 15 * (1 - d) ** 1.5 * np.clip(.85 + .25 * np.sin(y * 2.1 + 3 * _noise(r, h, w, 8)), .5, 1.1)
    colour = np.where(d < .3, 1, np.where(d < .65, 2, 4))
    colour = np.where(_noise(r, h, w, 8) > .68, 5, colour)
    return _soft(colour, alpha)


def land_textures():
    """The ww_t pictures the bridges draw with, for the ground set. Under 10 KB together."""
    r = np.random.RandomState(7712)
    return {
        "ww_tplank": kit.tex(_planks(r), PLANK),
        "ww_ttimber": kit.tex(_timber(r), TIMBER, two_sided=True),
        "ww_tsteel": kit.tex(_steel(r), STEEL, two_sided=True),
        "ww_tdeck": kit.tex(_deck(r), STEEL),
        "ww_ttruss": kit.tex(_truss(r), "000000 " + STEEL.split(" ", 1)[1], kind="cut"),
        "ww_treflb": kit.tex(_refl_bridge(r), MIRROR, kind="soft"),
        "ww_treflk": kit.tex(_refl_bank(r), MIRROR, kind="soft"),
    }


# ------------------------------------------------------------------------------------------------------------------ matrices
# Row vectors throughout, which is what the GX matrix stack uses: a point is p @ M, and a node's children are
# transformed by their own matrix first. Rx and Rz here match MTX_RotX33 and MTX_RotZ33 in the SDK.
def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, s], [0, -s, c]], dtype=float)


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]], dtype=float)


def rotor_matrix(frame):
    """The rotor at a frame: it spins clockwise seen from the south, then tips back by TILT about the x axis.

    Doing it in that order is the whole trick for the reflection. The spin happens in the rotor's own plane and
    the tip is a single x rotation after it, so a parent node that rotates about x by 90 degrees plus the tip
    leaves the two x rotations adding to exactly a quarter turn, and the rotor lands flat on the water at
    every frame rather than dipping through it."""
    return _rz(-2 * math.pi * frame / FRAMES) @ _rx(-TILT)


LAY_FLAT = _rx(math.pi / 2 + TILT)      # 440's mast node, which undoes the tip and then lays the model down


# ------------------------------------------------------------------------------------------------------------------ lofting
def _unit(v):
    v = np.asarray(v, dtype=float)
    return tuple(v / (np.linalg.norm(v) or 1))


def _loft(p, mat, rings, us, vs, normals=None, close=True):
    """Quads between equal rings of points."""
    n = len(rings[0])
    for k in range(len(rings) - 1):
        for i in range(n if close else n - 1):
            j = (i + 1) % n
            a, b, c, d = rings[k + 1][i], rings[k][i], rings[k][j], rings[k + 1][j]
            uj = us[i + 1] if j == 0 else us[j]
            uv = [(us[i], vs[k + 1]), (us[i], vs[k]), (uj, vs[k]), (uj, vs[k + 1])]
            ns = None if normals is None else [normals[k + 1][i], normals[k][i], normals[k][j], normals[k + 1][j]]
            p.quad(mat, tuple(a), tuple(b), tuple(c), tuple(d), uv, ns)


def _fan(p, mat, centre, ring, normal, flip=False, uv_r=.5):
    n = len(ring)
    for i in range(0, n, 2):
        pts = [ring[(i + k) % n] for k in range(3)]
        if flip:
            pts = pts[::-1]
        p.quad(mat, tuple(centre), *[tuple(q) for q in pts],
               [(.5, .5)] + [(.5 + (q[0] - centre[0]) * uv_r, .5 + (q[1] - centre[1]) * uv_r) for q in pts], normal)


# ------------------------------------------------------------------------------------------------------------------ 439
def _blade_geometry(p, turn):
    """One blade, turned about the rotor's axis. The stations carry the chord, the thickness, the twist (42
    degrees of pitch at the root, 6 at the tip), a sweep back against the turning and a little coning away from
    the mast, so a blade reads as a wing rather than a plank in every position.

    The section has a ridge down its front face. That ridge is what keeps the shading interesting as the blades
    turn: the two halves of the front face never catch the field's light the same way, while the face itself
    stays turned towards the camera, so no blade ever falls dark."""
    section = [(.50, 0), (.16, .52), (-.40, .20), (-.52, 0), (-.30, -.44), (.24, -.50)]
    us = [0, .18, .44, .54, .74, .90, 1.0]
    stations = [(.20, .30, .26, 42, 0.0, 0.0), (.85, .50, .17, 27, -.02, -.02), (1.85, .41, .115, 15, -.08, -.07),
                (2.80, .26, .07, 9, -.18, -.14), (ROTOR, .05, .018, 6, -.26, -.19)]
    rings, normals, vs = [], [], []
    for span, chord, thick, twist, sweep, cone in stations:
        b = math.radians(twist)

        def place(qx, qz):
            x, z = qx * chord, qz * thick
            return np.array([sweep + x * math.cos(b) - z * math.sin(b), span,
                             cone + x * math.sin(b) + z * math.cos(b)])
        pts, ns = [], []
        for i, (cx, cz) in enumerate(section):
            pts.append(place(cx, cz))
            edge = place(*section[(i + 1) % len(section)]) - place(*section[i - 1])
            ns.append(_unit([edge[2], 0, -edge[0]]))
        spin = _rz(turn)
        rings.append([q @ spin for q in pts])
        normals.append([tuple(np.array(n) @ spin) for n in ns])
        vs.append(1 - span / ROTOR)
    _loft(p, "ww_tblade", rings, us, vs, normals)


def _nacelle(p):
    """The nacelle as a loft of squarish sections along z, with its radiator at the tail and a little
    anemometer on top."""
    stations = [(-1.18, .38, .46, 7.04), (-1.02, .60, .66, 7.04), (-.30, .66, .72, 7.05), (.30, .62, .68, 7.03),
                (.50, .52, .58, 7.0), (.58, .44, .50, 7.0)]
    n = 8
    rings, normals, vs = [], [], []
    for z, w, h, cy in stations:
        pts, ns = [], []
        for i in range(n):
            a = 2 * math.pi * i / n + math.pi / n
            s, c = math.sin(a), math.cos(a)
            x = w / 2 * math.copysign(abs(s) ** .72, s)     # a rounded box rather than an ellipse
            y = h / 2 * math.copysign(abs(c) ** .72, c)
            pts.append(np.array([x, cy + y, z]))
            ns.append(_unit([x / (w / 2) ** 2, y / (h / 2) ** 2, 0]))
        rings.append(pts[::-1])                             # rings run south, so the points run the other way
        normals.append(ns[::-1])
        vs.append((.58 - z) / 1.76)
    _loft(p, "ww_tbody", rings, [i / n * 2 for i in range(n + 1)], vs, normals)
    _fan(p, "ww_tbody", np.array([0, 7.04, -1.18]), rings[0], (0, 0, -1), flip=True, uv_r=.8)
    with p.at(x=.12, z=-.90):
        p.tube("ww_tbody", [(.018, 7.34), (.014, 7.68)], n=4, rate=(.25, 1))
    p.box("ww_tdoor", .22, .04, .04, y=7.66, x=.12, z=-.90)


def turbine_mast(p):
    """Node 0 of 439: the concrete foot, the mast, its door and the nacelle. The mast is slim and tapers from
    a radius of .35 at the foot to .16 where it meets the nacelle, which is what gives the machine its height."""
    p.tube("ww_tfoot", [(.98, 0.0), (.98, .10), (.88, .20)], n=14, rate=(1 / 7, 1.6), cap="ww_tpad")
    p.tube("ww_tmast", [(.345, .14), (.272, 2.6), (.212, 4.9), (.158, 6.98)], n=10, rate=(1 / 10, 1 / 7.1))
    rings, normals = [], []                                 # the door, curved to the mast and standing just off it
    for y, rad in ((.20, .348), (.65, .335), (1.10, .322)):
        pts, ns = [], []
        for i in range(4):
            a = -.64 + 1.28 * i / 3
            pts.append(np.array([math.sin(a) * rad, y, math.cos(a) * rad]))
            ns.append((math.sin(a), 0, math.cos(a)))
        rings.append(pts)
        normals.append(ns)
    _loft(p, "ww_tdoor", rings, [i / 3 for i in range(4)], [1, .5, 0], normals, close=False)
    _nacelle(p)


def turbine_rotor(p):
    """Node 1 of 439, drawn around the hub: the spinner and three blades."""
    with p.at(pitch=90):                                    # a tube along y becomes one along +z
        p.tube("ww_tbody", [(.32, -.26), (.37, -.08), (.32, .14), (.18, .36), (.02, .52)],
               n=10, rate=(1 / 5, .8))
    for k in range(3):
        _blade_geometry(p, 2 * math.pi * k / 3 + .35)      # .35 so no blade sits dead vertical at rest


# ------------------------------------------------------------------------------------------------------------------ 440
def _on_water(q):
    """A point the reflection should occupy on the water, in the coordinates its mast node wants."""
    return tuple(np.asarray(q, dtype=float) @ LAY_FLAT.T)


def reflection_mast(p):
    """Node 0 of 440, designed on the water and then turned into the node's own space: the foot's smudge, the
    mast running south and narrowing, and the nacelle as a short dark bar under the hub. The strips are wider
    than the machine, because the paint's alpha is what draws the shape."""
    n = tuple(np.array([0, 1.0, 0]) @ LAY_FLAT.T)
    p.quad("ww_tmirr", _on_water((-.78, .03, -.16)), _on_water((-.78, .03, .62)), _on_water((.78, .03, .62)),
           _on_water((.78, .03, -.16)), [(0, .96), (0, .78), (1, .78), (1, .96)], n)
    strip = [(0.0, .52), (.7, .40), (1.5, .31), (2.3, .25), (MIRROR_HUB[2], .21)]
    for (z0, w0), (z1, w1) in zip(strip, strip[1:]):
        v0, v1 = 1 - z0 / MIRROR_HUB[2] * .92, 1 - z1 / MIRROR_HUB[2] * .92
        p.quad("ww_tmirr", _on_water((-w1, .032, z1)), _on_water((-w0, .032, z0)), _on_water((w0, .032, z0)),
               _on_water((w1, .032, z1)), [(0, v1), (0, v0), (1, v0), (1, v1)], n)
    p.quad("ww_tmirr", _on_water((-.20, .034, MIRROR_HUB[2] + .42)),
           _on_water((-.20, .034, MIRROR_HUB[2] - .30)), _on_water((.20, .034, MIRROR_HUB[2] - .30)),
           _on_water((.20, .034, MIRROR_HUB[2] + .42)), [(0, .10), (0, .30), (1, .30), (1, .10)], n)


def reflection_rotor(p):
    """Node 1 of 440, in the rotor's own plane exactly as 439's is: three soft blades and a hub smudge. Their
    normals point back along the axis, because laying the model flat turns that direction into the sky, and a
    reflection lit from underneath would be black."""
    for k in range(3):
        turn = _rz(2 * math.pi * k / 3 + .35)
        strip = [(.10, .24), (.55, .27), (1.05, .21), (1.45, .14), (MIRROR_ROTOR, .06)]
        for (s0, w0), (s1, w1) in zip(strip, strip[1:]):
            sweep0, sweep1 = -.13 * s0 / MIRROR_ROTOR, -.13 * s1 / MIRROR_ROTOR
            pts = [np.array([sweep1 - w1, s1, 0]), np.array([sweep0 - w0, s0, 0]),
                   np.array([sweep0 + w0, s0, 0]), np.array([sweep1 + w1, s1, 0])]
            v0, v1 = 1 - s0 / MIRROR_ROTOR, 1 - s1 / MIRROR_ROTOR
            p.quad("ww_tmirrb", *[tuple(q @ turn) for q in pts], [(0, v1), (0, v0), (1, v0), (1, v1)], (0, 0, -1))
    p.quad("ww_tmirrb", (-.26, .26, 0), (-.26, -.26, 0), (.26, -.26, 0), (.26, .26, 0),
           [(0, .82), (0, 1), (1, 1), (1, .82)], (0, 0, -1))


# ------------------------------------------------------------------------------------------------------------------ the prop file
def _fx(v, lo=-4096, hi=4096):
    return max(lo, min(hi, round(4096 * v)))


def _node_data(translation=None, rotation=None):
    """NNSG3dResNodeData and what follows it: a flag word, the rotation's first entry, then the translation and
    the rest of the rotation, in the order NNSi_G3dFuncSbc_NODEDESC reads them. The scale is always one."""
    flag = 31 << 11 | 0x0004                                # no matrix stack slot of its own, scale one
    if translation is None:
        flag |= 0x0001
    if rotation is None:
        flag |= 0x0002
    out = struct.pack("<Hh", flag, 4096 if rotation is None else _fx(rotation[0][0]))
    if translation is not None:
        out += struct.pack("<3i", *[round(4096 * 16 * v) for v in translation])  # translations are world units
    if rotation is not None:
        out += struct.pack("<8h", *[_fx(rotation[i][j]) for i, j in
                                   ((0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (2, 2))])
    return out.hex()


def _piece_model(draw, defs):
    """One node's geometry as a model dict, with the chunk ground line mesh_to_model adds taken back off."""
    p = kit.Piece(defs)
    draw(p)
    meshes = p.meshes(-16, -16)
    for me in meshes:
        me["positions"] = [(x, y - 1, z) for x, y, z in me["positions"]]
    model = kit.nsbmd.mesh_to_model({"name": "ww_node", "materials": [p.material(m["material"]) for m in meshes],
                                     "meshes": meshes}, (0, 0))
    return model, p.triangles()


def prop_model(name, mast, rotor, hub, box, defs, lay_flat=False):
    """A two-node prop in the stock shape. The SBC is the stock turbine's, command for command: the mast node is
    described and stored, its shapes are drawn at posScale, then the rotor node is described with no matrix
    restored first, which is what makes it the mast's child.

    box is (low corner, high corner) in tiles and has to cover the rotor's whole sweep, because the field tests
    it before it draws anything and a box built from the rest pose would cull a turbine whose blades were still
    on screen."""
    halves, materials, shapes, draw = [], [], [], []
    for source in (mast, rotor):
        model, triangles = _piece_model(source, defs)
        first = len(shapes)
        prims = kit.nsbmd.model_prims(model)
        for mi, si in kit.nsbmd.shape_material_pairs(model):
            mat = model["materials"][mi]
            if mat["name"] not in [m["name"] for m in materials]:
                materials.append(mat)
            shapes.append((f"polygon{len(shapes)}", prims[si][1]))
            draw.append(([m["name"] for m in materials].index(mat["name"]), len(shapes) - 1))
        halves.append((triangles, first, len(shapes)))
    model = kit.nsbmd.make_model(name, materials, shapes, draw=draw)
    sbc = ["2600000000"]
    for node, (_, first, last) in enumerate(halves):
        if node:
            sbc.append("06010000")
        sbc += [f"02{node:02x}01", "0b"]
        sbc += [c for mi, si in draw[first:last] for c in (f"04{mi:02x}", f"05{si:02x}")]
        sbc.append("2b")
    model["sbc"] = sbc + ["01"]
    model["nodes"] = [{"name": "ww_mast", "data": _node_data(rotation=LAY_FLAT if lay_flat else None)},
                      {"name": "ww_rotor", "data": _node_data(hub, rotor_matrix(0))}]
    model["info"].update(num_node=2, first_unused_mtx_stack_id=1)
    lo, hi = box
    scale = model["info"]["box_pos_scale"] / 4096
    model["info"].update({k: round(16 * v / scale * 4096) for k, v in
                          zip(("box_x", "box_y", "box_z", "box_w", "box_h", "box_d"),
                              (*lo, *[b - a for a, b in zip(lo, hi)]))})
    return kit.nsbmd.build_bmd([model]), sum(h[0] for h in halves)


def _rot5(m):
    """A rotation in the five-word form getRotDataByIdx_ reads: five entries shifted up three bits, with the
    sixth spread through the bits that leaves behind. The third row comes back as a cross product."""
    a, b, c, d, e, f = (_fx(m[i][j], -4096, 4095) for i, j in ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2)))
    u = f & 0x7FFF
    chunks = [(u >> 12) & 7, (u >> 9) & 7, (u >> 6) & 7, (u >> 3) & 7, u & 7]   # data[4], then data[0..3]
    return struct.pack("<5h", (a << 3) | chunks[1], (b << 3) | chunks[2], (c << 3) | chunks[3],
                       (d << 3) | chunks[4], (e << 3) | chunks[0])


def turbine_animation():
    """Animation 025: two nodes, a rotation for every frame, and a loop with nothing repeated.

    Node 0 asks for the model's own translation, rotation and scale, so 439's identity, 440's quarter turn and
    146's identity all come through untouched. Node 1 asks for the model's own hub position and carries only
    the turning. Frame i holds i/330 of a turn; the field adds a frame a tick and wraps the count back to 0, so
    the last step is the same size as every other one. The stock file held 121 frames with the end repeated,
    which is both far too fast and a small hitch twice a second."""
    rotations = b"".join(_rot5(rotor_matrix(i)) for i in range(FRAMES))
    index = b"".join(struct.pack("<H", i) for i in range(FRAMES))
    ofs_index = 40                                          # header, two offsets, node 0's tag, node 1's track
    ofs_rot5 = ofs_index + len(index)
    anm = b"J\0AC" + struct.pack("<HHIII", FRAMES, 2, 0, ofs_rot5, ofs_rot5)
    anm += struct.pack("<HH", 24, 28)
    anm += struct.pack("<I", 0x0004 | 0x0080 | 0x0400)                     # node 0: the model's own T, R and S
    anm += struct.pack("<III", 1 << 24 | 0x0004 | 0x0200, FRAMES << 16, ofs_index)
    anm += index + rotations
    anm += b"\0" * (-len(anm) % 4)
    d = kit.nsbmd.dict_build(["ww_turbine"], [struct.pack("<I", 8 + 40)])
    assert len(d) == 40, len(d)
    block = b"JNT0" + struct.pack("<I", 8 + len(d) + len(anm)) + d + anm
    return b"BCA0" + struct.pack("<HHIHHI", 0xFEFF, 1, 20 + len(block), 16, 1, 20) + block


# ------------------------------------------------------------------------------------------------------------------ bridges
def _beam(p, mat, a, b, w=.14, h=None, rate=.8, v=(0, 1)):
    """A rectangular beam from a to b, w across and h tall, kept upright where it can be."""
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    d = b - a
    length = np.linalg.norm(d) or 1
    d = d / length
    side = np.cross(d, [0, 1, 0])
    side = np.array([1.0, 0, 0]) if np.linalg.norm(side) < .05 else side / np.linalg.norm(side)
    up = np.cross(side, d)
    h = w if h is None else h
    corners = [side * w / 2 + up * h / 2, side * w / 2 - up * h / 2,
               -side * w / 2 - up * h / 2, -side * w / 2 + up * h / 2]
    for i in range(4):
        j = (i + 1) % 4
        p.quad(mat, tuple(b + corners[i]), tuple(a + corners[i]), tuple(a + corners[j]), tuple(b + corners[j]),
               [(length * rate, v[0]), (0, v[0]), (0, v[1]), (length * rate, v[1])], _unit(corners[i] + corners[j]))


def _post(p, mat, x, z, y0, y1, r=.09, cap=True):
    """A square post with a cap, which the camera sees from above as much as from the side. The field camera
    never goes north of it, so the north face isn't worth its triangles."""
    for (ax, az), (bx, bz), n in (((-r, r), (r, r), (0, 0, 1)), ((r, r), (r, -r), (1, 0, 0)),
                                  ((-r, -r), (-r, r), (-1, 0, 0))):
        p.quad(mat, (x + ax, y1, z + az), (x + ax, y0, z + az), (x + bx, y0, z + bz), (x + bx, y1, z + bz),
               [(0, 0), (0, (y1 - y0) * .7), (.3, (y1 - y0) * .7), (.3, 0)], n)
    if cap:
        p.flat(mat, x - r - .025, z - r - .025, x + r + .025, z + r + .025, y1 + .01,
               uv=[(0, 0), (0, .3), (.3, .3), (.3, 0)], div=(1, 1))


def _strip(p, mat, a, b, w=.09, facing=(0, 0, 1)):
    """A flat bar from a to b, facing one way. Braces and mid rails are thin enough that the two-sided paint
    does the rest, and a bridge has far too many of them to box every one."""
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    q = np.cross(b - a, facing)
    q = q / (np.linalg.norm(q) or 1) * w / 2
    length = np.linalg.norm(b - a)
    p.quad(mat, tuple(b + q), tuple(a + q), tuple(a - q), tuple(b - q),
           [(length * .7, 0), (0, 0), (0, .5), (length * .7, .5)], facing)


def _handrail(p, mat, points, w=.18, d=.08, across=(1, 0, 0)):
    """A handrail following a profile: its top and its two sides, since the camera looks down on it."""
    q = np.array(across, dtype=float) * w / 2
    for a, b in zip(points, points[1:]):
        a, b = np.array(a, dtype=float), np.array(b, dtype=float)
        length = np.linalg.norm(b - a)
        uv = [(0, 0), (0, .4), (length * .7, .4), (length * .7, 0)]
        p.quad(mat, tuple(a - q), tuple(a + q), tuple(b + q), tuple(b - q), uv, (0, 1, 0))
        for s in (1, -1):
            down = np.array([0, -d, 0])
            p.quad(mat, tuple(b + s * q), tuple(a + s * q), tuple(a + s * q + down), tuple(b + s * q + down),
                   uv, tuple(s * np.array(across, dtype=float)))


def _deck_top(p, x0, z0, x1, z1, y, axis, mat="ww_tplank", rate=.5):
    """Decking with the planks lying across the way you walk."""
    if axis == "x":
        uv = [(x0 * rate, 0), (x0 * rate, 1), (x1 * rate, 1), (x1 * rate, 0)]
        div = (max(1, round((x1 - x0) / 2)), 1)
    else:
        uv = [(z0 * rate, 1), (z1 * rate, 1), (z1 * rate, 0), (z0 * rate, 0)]
        div = (1, max(1, round((z1 - z0) / 2)))
    p.quad(mat, (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), uv, (0, 1, 0), div)


def _fascia(p, x0, z0, x1, z1, y, d, mat="ww_ttimber", rate=.6, seg=1):
    """The edge of a deck, which is most of what the camera sees of it. The long sides come in segments in x,
    because the land builder cambers a deck by lifting its corners and a single long quad wouldn't follow."""
    for i in range(seg):
        a, b = x0 + (x1 - x0) * i / seg, x0 + (x1 - x0) * (i + 1) / seg
        for z, n in ((z1, (0, 0, 1)), (z0, (0, 0, -1))):
            pts = [(a, y, z), (a, y - d, z), (b, y - d, z), (b, y, z)]
            uv = [(a * rate, 0), (a * rate, d * 1.6), (b * rate, d * 1.6), (b * rate, 0)]
            p.quad(mat, *(pts if n[2] > 0 else pts[::-1]), uv if n[2] > 0 else uv[::-1], n)
    for a, b, c, e, n in (((x1, y, z1), (x1, y - d, z1), (x1, y - d, z0), (x1, y, z0), (1, 0, 0)),
                          ((x0, y, z0), (x0, y - d, z0), (x0, y - d, z1), (x0, y, z1), (-1, 0, 0))):
        length = z1 - z0
        p.quad(mat, a, b, c, e, [(0, 0), (0, d * 1.6), (length * rate, d * 1.6), (length * rate, 0)], n)


def _rope(p, a, b, sag=.13):
    """A rope between two posts, sagging in the middle. Flat strips are enough at this thickness, because the
    timber picture is two-sided."""
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    points = [a + (b - a) * t / 2 - np.array([0, sag * 4 * (t / 2) * (1 - t / 2), 0]) for t in range(3)]
    for q, s in zip(points, points[1:]):
        d = np.array([0, .028, 0])
        p.quad("ww_ttimber", tuple(s + d), tuple(q + d), tuple(q - d), tuple(s - d),
               [(1, .45), (0, .45), (0, .6), (1, .6)])


def boardwalk(p, x0, z0, x1, z1, y, axis, rail=None, drop=1.5):
    """Weathered planks over a marsh: stringers, paired posts going down into the water with a brace between
    them, and a low rail with a sagging rope on the far side only, so nothing stands between the camera and
    the player.

    axis is the way you walk ("x" or "z") and y is the deck's top, which is the height the collision wants.
    rail names the side the rail goes on ("north", "south", "west" or "east"); by default it's the north side
    of an east-west walk and the west side of a north-south one, which is where the water is at Windworks.
    drop is how far the posts reach below the deck, so they still meet the water if the marsh sits lower."""
    y = y + .035
    _deck_top(p, x0, z0, x1, z1, y, axis)
    along, across = (x1 - x0, z1 - z0) if axis == "x" else (z1 - z0, x1 - x0)
    seg = max(1, round(along / 2)) if axis == "x" else 1
    _fascia(p, x0, z0, x1, z1, y, .16, seg=seg)
    at = (lambda t, s: (x0 + t, z0 + s)) if axis == "x" else (lambda t, s: (x0 + s, z0 + t))
    for s in (.28, across - .28):                                           # the stringers, in lengths the camber can bend
        for i in range(seg if axis == "x" else 1):
            a, b = at(along * i / seg + .04, s), at(along * (i + 1) / seg - .04, s)
            _strip(p, "ww_ttimber", (a[0], y - .27, a[1]), (b[0], y - .27, b[1]), w=.22,
                   facing=(0, 0, 1) if axis == "x" else (-1, 0, 0))
    n = max(2, round(along / 2.8) + 1)
    stations = [.35 + (along - .7) * i / (n - 1) for i in range(n)]
    for t in stations:
        for s in (.28, across - .28):
            x, z = at(t, s)
            _post(p, "ww_ttimber", x, z, y - drop, y - .10, r=.10, cap=False)
        a, b = at(t, .28), at(t, across - .28)
        _strip(p, "ww_ttimber", (a[0], y - .42, a[1]), (b[0], y - .42, b[1]), w=.13,
               facing=(1, 0, 0) if axis == "x" else (0, 0, 1))
    for t0, t1 in zip(stations, stations[1:]):                              # braces on the side the camera reads
        s = across - .28 if axis == "x" else .28
        a, b = at(t0, s), at(t1, s)
        _strip(p, "ww_ttimber", (a[0], y - .98, a[1]), (b[0], y - .36, b[1]), w=.14,
               facing=(0, 0, 1) if axis == "x" else (-1, 0, 0))
    rail = rail or ("north" if axis == "x" else "west")
    s = {"north": .12, "south": across - .12, "west": .12, "east": across - .12}[rail]
    m = max(2, round(along / 2.1) + 1)
    tops = []
    for i in range(m):
        t = .18 + (along - .36) * i / (m - 1)
        x, z = at(t, s)
        _post(p, "ww_ttimber", x, z, y - .12, y + .78, r=.075)
        tops.append((x, z))
    _handrail(p, "ww_ttimber", [(x, y + .86, z) for x, z in tops], w=.17, d=.075,
              across=(0, 0, 1) if axis == "x" else (1, 0, 0))
    for (x, z), (u, v) in zip(tops, tops[1:]):
        _rope(p, (x, y + .46, z), (u, y + .46, v))


def arch_bridge(p, x0, x1, z_foot, z_top0, z_top1, z_foot2, rise, y=0.0, drop=1.6):
    """A humped timber bridge running north-south, with railings on both sides.

    The deck follows the collision exactly - a straight climb, a flat top, a straight descent, with rise the
    height it gains over the feet at y - while its underside is a real arch, which is where the hump reads from
    the camera. The planks lie across the walk, timber cribs carry the ends, and two trestles stand in the
    river under the crown's shoulders."""
    profile = [(z_foot, 0.0), ((z_foot + z_top0) / 2, rise / 2), (z_top0, rise), (z_top1, rise),
               ((z_top1 + z_foot2) / 2, rise / 2), (z_foot2, 0.0)]

    def top(z):
        return y + .035 + rise * max(0.0, min(1.0, (z - z_foot) / (z_top0 - z_foot),
                                              (z_foot2 - z) / (z_foot2 - z_top1)))
    for (z0, h0), (z1, h1) in zip(profile, profile[1:]):
        a, b = y + .035 + h0, y + .035 + h1
        p.quad("ww_tplank", (x0 - .09, a, z0), (x0 - .09, b, z1), (x1 + .09, b, z1), (x1 + .09, a, z0),
               [(z0 * .5, 1), (z1 * .5, 1), (z1 * .5, 0), (z0 * .5, 0)], _unit([0, z1 - z0, -(b - a)]))
    span = z_foot2 - z_foot
    arch = []
    for i in range(8):                                                     # the intrados, deepest at the feet
        t = i / 7
        z = z_foot + span * t
        arch.append((z, top(z) - .30 - .95 * (1 - math.sin(math.pi * t) ** .8) - .18 * math.sin(math.pi * t)))
    for x, n in ((x0 - .03, (-1, 0, 0)), (x1 + .03, (1, 0, 0))):            # the two arched ribs
        for (z0, a), (z1, b) in zip(arch, arch[1:]):
            pts = [(x, top(z1) - .02, z1), (x, b, z1), (x, a, z0), (x, top(z0) - .02, z0)]
            uv = [(z1 * .6, 0), (z1 * .6, 1), (z0 * .6, 1), (z0 * .6, 0)]
            p.quad("ww_ttimber", *(pts if n[0] > 0 else pts[::-1]), uv if n[0] > 0 else uv[::-1], n)
    for z, out in ((z_foot, -1), (z_foot2, 1)):                             # abutments, stepped timber cribs
        z0, z1 = sorted((z - out * .1, z + out * .62))
        _fascia(p, x0 - .14, z0, x1 + .14, z1, y + .07, .72)
        p.flat("ww_ttimber", x0 - .14, z0, x1 + .14, z1, y + .07, rate=.6, div=(1, 1))
    for t in (.30, .70):
        z = z_foot + span * t
        for x in (x0 + .30, x1 - .30):
            _post(p, "ww_ttimber", x, z, y - drop, top(z) - .55, r=.11, cap=False)
        _strip(p, "ww_ttimber", (x0 + .30, y - drop * .55, z), (x1 - .30, top(z) - .70, z), w=.11)
        _strip(p, "ww_ttimber", (x1 - .30, y - drop * .55, z), (x0 + .30, top(z) - .70, z), w=.11)
    posts = [z_foot + .15, (z_foot + z_top0) / 2, (z_top0 + z_top1) / 2, (z_top1 + z_foot2) / 2, z_foot2 - .15]
    for x in (x0 + .13, x1 - .13):
        for z in posts:
            _post(p, "ww_ttimber", x, z, top(z) - .14, top(z) + .98, r=.09)
        rail = [(x, top(z) + 1.05 + .07 * math.sin(math.pi * (z - z_foot) / span), z) for z, _ in profile]
        _handrail(p, "ww_ttimber", rail, w=.22, d=.10)
        for a, b in zip(rail, rail[1:]):
            _strip(p, "ww_ttimber", (a[0], a[1] - .52, a[2]), (b[0], b[1] - .52, b[2]), w=.11,
                   facing=(-1, 0, 0) if x < (x0 + x1) / 2 else (1, 0, 0))


def footbridge(p, x0, x1, z0, z1, y, drop=5.2):
    """The white steel truss bridge over the gully, after Icirrus City's: a pale deck between two open trusses,
    a riveted girder under each edge, and inclined legs reaching down to the gully floor.

    The trusses are cut-out panels with real chords and posts over them, so the gully and the player both show
    through. y is the deck's top and drop is how far the legs reach below it; the gully at Windworks is four
    tiles below the deck with water in it, so the legs want to end under the surface rather than on it."""
    y = y + .035
    length = x1 - x0
    _deck_top(p, x0, z0, x1, z1, y, "x", mat="ww_tdeck", rate=.42)
    seg = max(1, round(length / 2))                     # lengths the land builder's camber can bend as one piece
    _fascia(p, x0, z0, x1, z1, y - .04, .72, mat="ww_tsteel", rate=.75, seg=seg)
    bays = max(3, round(length / 1.35))
    cuts = [x0 + length * i / seg for i in range(seg + 1)]
    for z, n in ((z0 + .10, (0, 0, -1)), (z1 - .10, (0, 0, 1))):
        for a, b in zip(cuts, cuts[1:]):
            a, b = max(a, x0 + .05), min(b, x1 - .05)
            pts = [(a, y + .78, z), (a, y + .06, z), (b, y + .06, z), (b, y + .78, z)]
            uv = [((a - x0) / length * bays, 0), ((a - x0) / length * bays, 1),
                  ((b - x0) / length * bays, 1), ((b - x0) / length * bays, 0)]
            p.quad("ww_ttruss", *(pts if n[2] > 0 else [pts[3], pts[2], pts[1], pts[0]]),
                   uv if n[2] > 0 else [uv[3], uv[2], uv[1], uv[0]], n)
            _strip(p, "ww_tsteel", (a, y + .02, z), (b, y + .02, z), w=.12, facing=n)
        _handrail(p, "ww_tsteel", [(x, y + .88, z) for x in cuts], w=.16, d=.09, across=(0, 0, 1))
        for i in range(bays + 1):
            x = x0 + .05 + (length - .10) * i / bays
            if i in (0, bays) or i % 2 == 0:
                _post(p, "ww_tsteel", x, z, y - .05, y + .88, r=.065)
    for i in range(0, bays + 1, 2):                                         # cross girders under the deck
        x = x0 + .2 + (length - .4) * i / bays
        _strip(p, "ww_tsteel", (x, y - .74, z0 + .12), (x, y - .74, z1 - .12), w=.17, facing=(1, 0, 0))
    for at, lean in ((x0 + length * .20, -.85), (x1 - length * .20, .85)):  # legs, splayed towards the bank
        feet = []
        for z in (z0 + .26, z1 - .26):
            foot = (at + lean, y - drop, z + (-.35 if z < (z0 + z1) / 2 else .35))
            feet.append(foot)
            _beam(p, "ww_tsteel", (at, y - .55, z), foot, w=.23, h=.23, rate=.7)
            p.flat("ww_tsteel", foot[0] - .34, foot[2] - .34, foot[0] + .34, foot[2] + .34, y - drop + .30,
                   rate=.8, div=(1, 1))                                     # a bearing pad in the water
        a, b = feet
        _beam(p, "ww_tsteel", (a[0], y - drop * .58, a[2]), (b[0], y - drop * .58, b[2]), w=.09, h=.11)
        _strip(p, "ww_tsteel", (a[0], y - drop * .86, a[2]), (b[0], y - drop * .34, b[2]), w=.10, facing=(1, 0, 0))
        _strip(p, "ww_tsteel", (b[0], y - drop * .86, b[2]), (a[0], y - drop * .34, a[2]), w=.10, facing=(1, 0, 0))


def reflection(p, kind, x0, z0, x1, z1, y, axis="x", rate=None):
    """A soft dark shape lying on water: kind is "bridge" (or "arch") for a mirrored span, "bank" for the shelf
    under a cliff foot or a shoreline.

    The rectangle is the water the shape may occupy and y is the surface, with the picture sitting .03 above it.
    axis is the way the mirrored thing runs, and the picture fades away from the thing itself, which is towards
    the camera: an east-west bridge wants its rectangle south of the span (z0 under the girder), and a
    north-south one wants its rectangle beside the span with axis="z". rate sets how often the picture repeats
    along the span; by default a bridge gets a bay about every tile and a bank a scallop every two."""
    mat = "ww_treflk" if kind == "bank" else "ww_treflb"
    y = y + .03
    if axis == "x":
        r = rate if rate is not None else (x1 - x0) / (2.2 if kind == "bank" else 1.35)
        uv, div = [(0, 0), (0, 1), (r, 1), (r, 0)], (max(1, round(x1 - x0)), 1)
    else:
        r = rate if rate is not None else (z1 - z0) / (2.2 if kind == "bank" else 1.35)
        uv, div = [(0, 1), (r, 1), (r, 0), (0, 0)], (1, max(1, round(z1 - z0)))
    p.quad(mat, (x0, y, z0), (x0, y, z1), (x1, y, z1), (x1, y, z0), uv, (0, 1, 0), div)


# ------------------------------------------------------------------------------------------------------------------ writing
def _committed(path):
    """The shared texture set as it's committed, so our ww_t entries go after the whole region's pictures and a
    rerun can't disturb them or pile up copies of its own."""
    rel = path.relative_to(ROOT).as_posix()
    return subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{rel}"],
                          capture_output=True, check=True).stdout


def build():
    """Everything this file owns, as bytes, with the counts beside it."""
    base = _committed(TEXSET)
    blob, defs, _ = kit.pack(prop_textures(), base=base)
    hub = tuple(np.array(MIRROR_HUB) @ LAY_FLAT.T)
    turbine, t1 = prop_model("ww_turbine", turbine_mast, turbine_rotor, HUB,
                             ((-ROTOR - .3, 0, -1.3), (ROTOR + .3, HUB[1] + ROTOR, 1.7)), defs)
    mirrored, t2 = prop_model("ww_mirror", reflection_mast, reflection_rotor, hub,
                              ((-MIRROR_ROTOR - .3, -.2, -.4),
                               (MIRROR_ROTOR + .3, .4, MIRROR_HUB[2] + MIRROR_ROTOR + .2)), defs, lay_flat=True)
    files = {MODELS / "prop_model_439.nsbmd": turbine, MODELS / "prop_model_440.nsbmd": mirrored,
             ANIMATION: turbine_animation(), TEXSET: blob}
    return files, {"439": t1, "440": t2, "base": base}


def _texture_bytes(textures):
    return sum(t["img"].nbytes if t["kind"] == "soft" else t["img"].nbytes // 2 for t in textures.values()) + \
        sum(2 * len(t["pal"]) for t in textures.values())


def _piece_counts():
    """The bridges as the plan actually asks for them, which is the honest way to count their triangles."""
    _, defs, _ = kit.pack(land_textures())
    cases = {
        "boardwalk": lambda p: boardwalk(p, *plan.DECKS["boardwalk"][0], plan.DECKS["boardwalk"][1], "x"),
        "boardwalk_east": lambda p: boardwalk(p, *plan.DECKS["boardwalk_east"][0], 0, "x"),
        "boardwalk_north": lambda p: boardwalk(p, *plan.DECKS["boardwalk_north"][0], 0, "z"),
        "arch_bridge": lambda p: arch_bridge(p, 26, 29, 42, 45, 47, 50, 1),
        "footbridge": lambda p: footbridge(p, 30, 38, 17, 19, plan.DECKS["footbridge"][1]),
        "reflection bridge": lambda p: reflection(p, "bridge", 30, 19, 38, 22.5, 0),
        "reflection bank": lambda p: reflection(p, "bank", 9, 11, 25, 13, 4),
    }
    out = {}
    for name, draw in cases.items():
        p = kit.Piece(defs)
        draw(p)
        out[name] = p.triangles()
    return out


def _decode_rot5(data):
    """getRotDataByIdx_'s arithmetic, so the check reads the animation the way the game does."""
    s16 = lambda v: ((v + 32768) % 65536) - 32768  # noqa: E731
    w = struct.unpack("<5h", data)
    f, e, out = s16(w[4] & 7), w[4] >> 3, []
    for i in range(4):
        f = s16((f << 3) | (w[i] & 7))
        out.append(w[i] >> 3)
    f = s16(f << 3) >> 3
    rows = np.array([out[:3], [out[3], e, f]], dtype=float) / 4096
    return np.vstack([rows, np.cross(rows[0], rows[1])])


def check(files, counts):
    problems = []
    for path, blob in files.items():
        if not path.exists() or path.read_bytes() != blob:
            problems.append(f"{path.name} doesn't match this source")
    if counts["439"] > 500 or counts["440"] > 60:
        problems.append(f"triangle budgets: 439 {counts['439']}, 440 {counts['440']}")
    pieces = _piece_counts()
    problems += [f"{n} is {c} triangles" for n, c in pieces.items() if c > 250]
    land = _texture_bytes(land_textures())
    if land > 10 * 1024:
        problems.append(f"land textures are {land} bytes")

    old, new = kit.nsbtx.parse(counts["base"]), kit.nsbtx.parse(files[TEXSET])
    keep = [t for t in old["textures"] if not t["name"].startswith("ww_")]
    if [(t["name"], t["data"]) for t in new["textures"][:len(keep)]] != [(t["name"], t["data"]) for t in keep]:
        problems.append("the shared texture set's own pictures moved")
    if [t["name"] for t in new["textures"][len(keep):]] != list(prop_textures()):
        problems.append("the ww_t entries aren't the ones this file makes")

    anm, base = files[ANIMATION], 20 + 8 + 40
    frames, nodes, _, _, rot5 = struct.unpack_from("<HHIII", anm, base + 4)
    if (frames, nodes) != (FRAMES, 2):
        problems.append(f"the animation has {frames} frames and {nodes} nodes")
    steps = [_decode_rot5(anm[base + rot5 + 10 * i: base + rot5 + 10 * (i + 1)]) for i in range(FRAMES)]
    if any(abs(np.linalg.det(m) - 1) > .01 or np.abs(m @ m.T - np.eye(3)).max() > .01 for m in steps):
        problems.append("a frame of the animation isn't a rotation")
    turn = [np.array([0, 1.0, 0]) @ m for m in steps]
    gaps = [float(np.linalg.norm(turn[(i + 1) % FRAMES] - turn[i])) for i in range(FRAMES)]
    if max(gaps) - min(gaps) > .004:
        problems.append(f"the loop isn't even: steps {min(gaps):.4f} to {max(gaps):.4f}")
    flat = max(abs(float((np.array([math.sin(a), math.cos(a), 0]) @ steps[i] @ LAY_FLAT)[1]))
               for i in range(0, FRAMES, 7) for a in (0, 1.1, 2.4))
    if flat > .01:
        problems.append(f"the reflected rotor leaves the water by {flat:.3f} of its radius")
    if 11.05 + MIRROR_HUB[2] + MIRROR_ROTOR > plan.POOL[3]:
        problems.append("the reflection doesn't fit the pool")
    for n in (439, 440):
        m = kit.nsbmd.parse_bmd(files[MODELS / f"prop_model_{n}.nsbmd"])["models"][0]
        if [q["name"] for q in m["nodes"]] != ["ww_mast", "ww_rotor"] or m["info"]["num_node"] != 2:
            problems.append(f"prop {n} hasn't got the stock two nodes")
    return problems, pieces, land


def main():
    files, counts = build()
    if "--check" not in sys.argv:
        for path, blob in files.items():
            path.write_bytes(blob)
    problems, pieces, land = check(files, counts)
    print(f"439 {counts['439']} triangles, 440 {counts['440']}, animation {FRAMES} frames "
          f"({FRAMES / 60:.1f} s a turn), prop textures {_texture_bytes(prop_textures())} B, "
          f"land textures {land} B")
    print("pieces: " + ", ".join(f"{n} {c}" for n, c in pieces.items()))
    for problem in problems:
        print("  !", problem)
    print("check ok" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
