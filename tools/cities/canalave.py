"""Canalave City's middle and south (MAP_048 and MAP_049), refreshed from the original chunks.

The audit rejected what had accumulated here -- a crane, a forge, a second gate, red brick, beacons, a pergola,
globes, bunting, and second sets of lamps, rails and bollards -- so this builder starts from Platinum's own chunks
through city_kit.Chunk and none of it can come back by accident. What the town gets instead is what it already had,
drawn cleanly: one pale green-grey paving with darker rows along the quays, stone canal walls with the original red
and white posts, calm water, two small boats in the north basin, flower boxes on the blue-roofed houses, and the
drawbridge finished properly. The shared pieces live in canalave_pieces.py, because the north harbour draws with
them too and the join at z 704 shouldn't show two towns meeting.

Collision needs a note, because MAP_048 changed in two different ways. Its north end was opened to join the harbour,
so this builder takes today's collision and height plates from origin/main and draws ground to match them; the two
ferries that used to moor in that basin went with the opening. Everything south of there keeps the original
collision, which means two tiles come back: (36, 721) and (40, 721) were blocked only for the pergola's plinths,
and the pergola is gone. MAP_049's collision, heights and props never changed at all. Today's MAP_048 plates
did lose one thing in the south, though: the drawbridge's own plate, which is why the player sank half a tile into
the deck and the renderer cut the deck away around them. That plate comes back from the original.

The drawbridge is two animated props rather than chunk geometry, and the ferry scene opens them. This builder
rewrites their display lists and their embedded picture while leaving the six nodes, their order, the SBC and which
shape hangs on which node exactly as Platinum left them, and it asserts that on every run.

Run it, or pass --check to prove the shipped files match this source.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canalave_pieces as P  # noqa: E402
import city_kit as C  # noqa: E402

kit, nsbmd, nsbtx = C.kit, C.nsbmd, C.nsbtx
UP = (0, 1, 0)
CHUNKS = {"048": (32, 704), "049": (32, 736)}

# What the old Canalave builders left in shared set 015. I checked every map chunk's materials before listing
# these, which covers Canalave and its neighbours (682 and 683 to the north, 173, 174 and 050 around it) as well
# as Iron, Fullmoon and Newmoon Island, and none of them names any of these any more. What a neighbour does need
# stays: most of vb_ for Verity Bluffs, a few r202_ pictures, cn_lamp and my_ for the yacht. Without this the set
# reached 148480 bytes of texels and Canalave stopped loading at all, out of texture memory on the warp in.
RETIRED = """cn_beacon cn_brick cn_bunting cn_cable cn_cargo cn_darklamp cn_ferry cn_forge cn_gate cn_ivy cn_lighthouse
cn_plaza cn_road cn_skyline cn_steel cn_stone cn_truss cn_wood cn_slate r202_cobble r202_blossom r202_suntree
r202_brook vb_cliff vb_waterfall as_toudai1 as_toudai2 c13_ho04a c13_ho04b c13_ship_04_1 d5_conte01a_lm2
ko_light my_sea b2_h02_hasi1 b2_h02_hasi2 b2_h02_hasi3 b2_h02_hasi4 b2_h02_hasi5 b2_h02_hasi6 b2_h02_hasi7
b2_h02_light b2_h02_mizo b2_bench b2_c3_bayblock2 b2_c3_baypole b2_c3_bayroad b2_c3_baysaku b2_c3_bayyuka2
b2_c3_common b2_c3_line b2_c3_minato1 b2_c3_sanbashi b2_c3_sanbashi2 b2_c3bay_yuka3 b2_h_kage b2_c3bay_yuka1
b2_cn_bluff b2_tw_win b2_kusa01 b2_sea_zanami b2_sp_wall_a b2_sp_yuka_c b2_tw_portal""".split()


# ---------------------------------------------------------------- this town's own pictures

def _bloom():
    """Flowers in a box: a dark green mound with a few clear heads, not confetti."""
    img = np.full((32, 32), 1, "uint8")
    rng = np.random.default_rng(7)
    for _ in range(90):
        x, y = int(rng.integers(0, 31)), int(rng.integers(0, 31))
        img[y:y + 2, x:x + 2] = 2
    for x, y, tone in ((5, 6, 3), (14, 4, 4), (24, 7, 3), (8, 16, 5), (19, 14, 3), (27, 18, 4),
                       (4, 25, 4), (15, 24, 3), (25, 27, 5), (11, 10, 3), (22, 22, 3)):
        img[y:y + 3, x:x + 3] = tone
        img[y + 1, x + 1] = 6
    img[0] = img[-1] = 0
    return img


def _painted():
    """A blue-painted flower box, the colour of the roofs above it, with boards and a rim."""
    img = np.full((16, 32), 1, "uint8")
    img[:3] = 3
    img[3] = 0
    img[8] = 0
    img[13:] = 0
    img[:, ::8] = 0
    img[4:8, 2:9] = 2
    img[9:13, 18:27] = 2
    return img


def _lantern():
    """The bridge keeper's lamp glass: warm all over, because a box samples only part of the picture on each
    face. cvs_lamp holds glass alone, so the engine can light it after dark."""
    img = np.full((32, 32), 3, "uint8")
    img[6:26] = 4
    img[11:21] = 5
    img[:, ::16] = 0
    img[::16] = 0
    return img


def _worn():
    """The Harbor Inn's step: grey boards, a split one, and a dark worn middle where feet land."""
    img = np.zeros((32, 32), "uint8")
    for i in range(4):
        a = img[i * 8:(i + 1) * 8]
        a[:] = 2
        a[0] = 0
        a[1] = 3
        a[6:] = 1
    img[10:23, 9:24] = np.where(img[10:23, 9:24] == 0, 0, 1)
    img[18, 3:20] = 0
    img[19, 12:20] = 0
    return img


def textures():
    tex = kit.tex
    return {
        "cvs_lamp": tex(_lantern(), "232a33 d8b068 f0d488 f8e6a8 fcf2c8 fffae0", lit=False),
        "cvs_bloom": tex(_bloom(), "245c32 358244 4da05a e04a5e f59a3a f4eef8 f8d84a"),
        "cvs_box": tex(_painted(), "16365e 1d4e8b 2e6aa8 5a94c5"),
        "cvs_worn": tex(_worn(), "33291e 5a4a38 7e6c56 a08a6e"),
    }


# ---------------------------------------------------------------- small town pieces

def flower_box(p, x, z, y=.80):
    """A window box under a blue-roofed house's round window: blue boards, iron brackets, and flowers that sit
    in it rather than hovering. The house front is at z, and the box hangs on the camera side of it."""
    p.box("cvs_box", .88, .24, .26, y=y, x=x, z=z + .16)
    with p.at(x, y + .22, z + .16):
        for dx in (-.28, 0, .28):
            with p.at(dx, 0, 0):
                p.tube("cvs_bloom", [(.16, 0), (.19, .07), (.13, .16), (.04, .21)], n=8, rate=(.25, 2.2))
    for s in (-1, 1):
        P.iron(p, (x + s * .34, y - .02, z + .26), (x + s * .34, y - .20, z + .02), .022)


def keeper_lamp(p, x, z):
    """A small bridge-keeper's lamp on a pier corner: an iron stand, a square lantern, and a cap. Head
    height on purpose, so four of them frame the bridge without hiding anyone on the deck."""
    P._shadow(p, x, z, .65)
    with p.at(x, 0, z):
        p.box("cvp_stone", .42, .12, .42, top="cvp_coping")
        p.tube("cvp_iron", [(.11, .10), (.07, .18), (.05, 1.55), (.09, 1.61)], n=8, rate=(.25, 1), smooth=False)
        p.box("cvp_iron", .40, .05, .40, y=1.61)
        p.box("cvs_lamp", .38, .46, .38, y=1.66)
        for sx in (-1, 1):
            for sz in (-1, 1):
                p.box("cvp_iron", .045, .50, .045, y=1.64, x=sx * .175, z=sz * .175)
        p.tube("cvp_iron", [(.28, 2.14), (.19, 2.25), (.04, 2.35)], n=4, rate=(.25, 1), smooth=False)


def pier(p, ox, oz):
    """The ferry pier, redrawn where Platinum put its flat bridge-textured slab: planks with an edge, beams under
    them, and piles going down into the water. The sailor stands on it, so the top stays at ground level."""
    def q(x, z):
        return x - ox, z - oz
    x0, z0 = q(43.9, 748.8)
    x1, z1 = q(46.2, 752.2)
    p.flat("cvp_plank", x0, z0, x1, z1, .03, uv=[(0, 0), (0, 3.4), (2.3, 3.4), (2.3, 0)], div=(2, 3))
    for a, b in (((x0, z0), (x1, z0)), ((x1, z0), (x1, z1)), ((x1, z1), (x0, z1))):
        P.timber(p, (a[0], -.06, a[1]), (b[0], -.06, b[1]), .09)
    for x in (x0 + .25, (x0 + x1) / 2, x1 - .18):
        P.timber(p, (x, -.22, z0 + .1), (x, -.22, z1 - .1), .07)
    for x, z in ((x1 - .16, z0 + .16), (x1 - .16, z1 - .16), (x1 - .16, (z0 + z1) / 2),
                 ((x0 + x1) / 2, z0 + .14), ((x0 + x1) / 2, z1 - .14)):
        with p.at(x, 0, z):
            p.tube("cvp_wood", [(.11, -.72), (.11, .10), (.085, .16)], n=8, rate=(.25, 1.2), smooth=False)
    P.bollard(p, x1 - .35, z0 + .45, y=.03)
    P.bollard(p, x1 - .35, z1 - .45, y=.03)


def moored(p, ox, oz, x, z, yaw, side):
    """A small boat tied to a quay: bollards on the paving and ropes that really reach its cleats. side is -1 for
    the west quay and 1 for the east."""
    P.boat(p, x - ox, z - oz, yaw=yaw)
    bx = x + side * 1.35
    fwd = -1 if yaw == 0 else 1
    for dz, cz in ((-1.5, -1.27), (1.5, 1.62)):
        P.bollard(p, bx - ox, z + dz - oz)
        P.rope(p, (bx - ox, .48, z + dz - oz),
               (x + side * .60 - ox, -.12, z + fwd * cz - oz), sag=.05)


# ---------------------------------------------------------------- the town

def _defs_with_stock(defs, chunk):
    """The original grass, which role ground redraws in place, as a material this builder can draw with."""
    defs = dict(defs)
    defs["ngrass"] = {"name": "ngrass", "texture": "ngrass", "palette": "grass", "size": [16, 16],
                      "repeat": [True, True], "polygon_attr": {"lights": 1, "cull": "back", "fog": True}}
    return defs


def lawn(p, x0, z0, x1, z1, ox, oz):
    p.flat("ngrass", x0 - ox, z0 - oz, x1 - ox, z1 - oz, 0,
           uv=[(x0, z0), (x0, z1), (x1, z1), (x1, z0)])


def town(map_id, defs):
    """One chunk, drawn in world tiles and converted as it goes. Rectangles are (x0, z0, x1, z1) in the world,
    because that's how the town reads on a plan and how the join with the harbour is written down."""
    ox, oz = CHUNKS[map_id]
    c = C.Chunk(map_id)
    today = C.Chunk("048", rev="origin/main") if map_id == "048" else None
    if today is not None:
        c.permissions = [list(r) for r in today.permissions]
        c.permissions[721 - oz][36 - ox] = 0          # the pergola's plinths, gone with the pergola
        c.permissions[721 - oz][40 - ox] = 0
        for x in (40, 57, 58):                        # the terrace benches; no scripted walk uses these tiles
            c.permissions[706 - oz][x - ox] = 0x8000
        c.props = [q for q in today.props if q["model"] != 191]     # benches redrawn below, in place
    else:
        c.props = [q for q in c.props if q["model"] != 36]          # the globe lamps, redrawn below
        c.permissions[756 - oz][42 - ox] = 0          # the dropped second lamp's tile, open again

    def gone(mat, mid, corners):
        """Take away everything this builder draws again, and keep the rest of Platinum's town: the trees and
        their shade, the forest, the grass, and the green planters beside the houses."""
        if any(k in mat for k in ("base", "road", "sea_", "seaside", "rale", "light", "bridge")):
            return True
        if map_id == "048" and ("tree" in mat or "tshadow" in mat):
            # The library terrace was opened behind the library, so the trees that stood in it go. The west and
            # east borders stay, which is what stops the north end reading as a cleared lot.
            return 34 < ox + mid[0] < 62 or (ox + mid[0] < 34 and "tshadow" in mat)
        return False

    c.drop(gone)
    p = kit.Piece(_defs_with_stock(defs, c))

    def pave(x0, z0, x1, z1, dark=False):
        (P.paving_dark if dark else P.paving)(p, x0 - ox, z0 - oz, x1 - ox, z1 - oz, world=(ox, oz))

    def pts(*q):
        return [(x - ox, z - oz) for x, z in q]

    if map_id == "048":
        # The north end, as today's collision has it: a terrace west of the basin, the harbour quay east of it,
        # and the canal keeping its full width to z 704. The west wall steps out to x 44 at z 714, where
        # Platinum's canal begins.
        lawn(p, 32, 704, 34, 715, ox, oz)
        pave(34, 704, 41, 714)
        pave(41, 704, 42, 714, dark=True)
        pave(34, 714, 43, 715)
        pave(43, 714, 44, 715, dark=True)
        pave(32, 715, 43, 736)
        pave(43, 715, 44, 736, dark=True)
        pave(50, 704, 51, 736, dark=True)
        pave(51, 704, 62, 736)
        P.water(p, 42 - ox, 0, 50 - ox, 714 - oz, world=(ox, oz))
        P.water(p, 44 - ox, 714 - oz, 50 - ox, 736 - oz, world=(ox, oz))

        # Walls. Land is on the left, so the west side is walked northwards and the east southwards. The north
        # edge closes where the harbour ramp doesn't land, and nothing stands near Cyrus at (51, 704).
        P.quay_wall(p, pts((42, 704), (38.8, 704)))
        P.quay_wall(p, pts((35.8, 704), (35, 704)))
        P.quay_face(p, pts((44, 722.6), (44, 714), (42, 714), (42, 704)))
        P.parapet(p, pts((44, 722.6), (44, 714), (42, 714), (42, 704)))
        P.quay_face(p, pts((44, 736), (44, 722.6)))
        P.parapet(p, pts((44, 736), (44, 728.6)))
        P.quay_face(p, pts((50, 704), (50, 736)))
        P.parapet(p, pts((50, 704), (50, 722.6)))
        P.parapet(p, pts((50, 728.6), (50, 736)))
        P.kerb(p, pts((34, 704), (34, 715), (32, 715)))
        P.kerb(p, pts((32, 715), (32, 736)))
        P.kerb(p, pts((62, 704), (62, 736)))

        # The two boats, both in the north basin. South of the bridge the canal is the ferry's lane and the
        # player's surf lane, and neither boat belongs in it.
        moored(p, ox, oz, 43.0, 710.0, yaw=0, side=-1)
        moored(p, ox, oz, 49.18, 711.0, yaw=180, side=1)
        for x, z in ((43.28, 719.5), (50.72, 719.5), (43.28, 735.5), (50.72, 735.5)):
            P.post(p, x - ox, z - oz)
        for z in (716, 718):
            P.bench(p, 53.5 - ox, z - oz, yaw=-90)
        # One quiet reason each for the opened terraces: a bench looking north over the harbour, well clear of
        # the ramp and of Cyrus, and planters along the library's back wall.
        P.bench(p, 40.4 - ox, 706.0 - oz, yaw=180)
        P.bench(p, 57.5 - ox, 706.0 - oz, yaw=180)
        for x in (35.6, 37.5):
            p.box("cvs_box", 1.2, .34, .44, x=x - ox, z=713.6 - oz)
            with p.at(x - ox, .32, 713.6 - oz):
                for dx in (-.36, 0, .36):
                    with p.at(dx, 0, 0):
                        p.tube("cvs_bloom", [(.18, 0), (.21, .09), (.14, .20), (.04, .26)], n=8, rate=(.25, 2.2))
        for x, z in ((43.05, 722.5), (43.05, 728.5), (50.95, 722.5), (50.95, 728.5)):
            keeper_lamp(p, x - ox, z - oz)
        flower_box(p, 54 + 1.01 - ox, 731.5 + 1.05 - oz)
        # The Harbor Inn: a worn step and one shabby planter, and nothing over the door, where the cold glow is.
        p.flat("cvs_worn", 57.7 - ox, 713.5 - oz, 59.3 - ox, 714.2 - oz, .035,
               uv=[(0, 0), (0, 1), (1, 1), (1, 0)], div=(1, 1))
        p.box("cvs_worn", .62, .34, .42, x=60.5 - ox, z=713.62 - oz)
        with p.at(60.5 - ox, .32, 713.62 - oz):
            p.tube("cvs_bloom", [(.24, 0), (.27, .08), (.16, .18), (.04, .23)], n=8, rate=(.25, 2.2))
    else:
        pave(32, 736, 43, 758)
        pave(43, 736, 44, 758, dark=True)
        pave(50, 736, 51, 758, dark=True)
        pave(51, 736, 62, 758)
        P.water(p, 44 - ox, 0, 50 - ox, 764 - oz, world=(ox, oz))
        # The parapet opens for the ferry pier and stops where the town does; the stone face runs on into the
        # trees and closes the canal's south end, so the water doesn't just stop against grass.
        P.quay_face(p, pts((44, 764), (44, 736)))
        P.parapet(p, pts((44, 748.7), (44, 736)))
        P.parapet(p, pts((44, 758), (44, 752.3)))
        P.quay_face(p, pts((50, 736), (50, 764)))
        P.parapet(p, pts((50, 736), (50, 758)))
        P.quay_face(p, pts((50, 764), (44, 764)))
        P.kerb(p, pts((32, 736), (32, 758)))
        P.kerb(p, pts((62, 736), (62, 752)))
        P.kerb(p, pts((32, 758), (44, 758)))
        P.kerb(p, pts((50, 758), (62, 758)))
        for x0, x1 in ((34, 42), (52, 60)):                 # a border course, so the plazas aren't one field
            pave(x0, 743, x1, 743.35, dark=True)
            pave(x0, 750.65, x1, 751, dark=True)
            pave(x0, 743, x0 + .35, 751, dark=True)
            pave(x1 - .35, 743, x1, 751, dark=True)
        pier(p, ox, oz)
        for x, z in ((43.28, 743.5), (50.72, 743.5), (50.72, 751.5)):
            P.post(p, x - ox, z - oz)
        P.lamp(p, 42.5 - ox, 753.5 - oz)   # Platinum had a second three tiles south; one is enough
        for x, z in ((55, 747.5), (40, 747.5), (39, 739.5)):
            flower_box(p, x + 1.01 - ox, z + 1.05 - oz)
    # Darker border courses where the paving meets tree lines and the quay, so the routes read.
    z1 = 736 if map_id == "048" else 758
    for x0, x1, a, b in ((32, 32.35, oz + 11 if map_id == "048" else oz, z1), (61.65, 62, oz, z1),
                         (42.65, 43, 714 if map_id == "048" else oz, z1), (51, 51.35, oz, z1)):
        P.paving_dark(p, x0 - ox, a - oz, x1 - ox, b - oz, y=.008, world=(ox, oz))
    c.add(p)
    if today is None:
        return c.pack()
    # Today's plates, plus the original's drawbridge plate (local x 12..18, z 19..24 at street height, lying over
    # the canal's water plate). The engine picks the plate nearest the height you're already at, so walking on
    # from the street keeps you on the deck and surfing underneath keeps you on the water.
    plates = C.mapdata.bdhc_plates(C.mapdata.read_bdhc(today.sections["bdhc"]))
    stock = C.mapdata.bdhc_plates(C.mapdata.read_bdhc(C.Chunk("048").sections["bdhc"]))
    bridge_plate = next(q for q in stock if q[4] == (0, 4096, 0) and q[5] == -65536
                        and q[0] < 0 < q[2] and q[1] > 0)
    return c.pack(bdhc=C.mapdata.write_bdhc(C.mapdata.build_bdhc([bridge_plate, *plates])))


# ---------------------------------------------------------------- the drawbridge

# One 128x128 picture in the prop, because each shape carries one material and the shapes can't change. Colour 0
# is transparent, which the chain needs, so nothing else uses it.
ATLAS = {"plank": (0, 0, 64, 64), "timber": (64, 0, 64, 32), "iron": (64, 32, 32, 32),
         "chain": (0, 64, 64, 16), "end": (96, 32, 32, 32), "dark": (64, 64, 32, 32), "pale": (96, 64, 32, 32)}
PALETTE = "000000 3d2812 644424 86603a a87e52 c8a673 e0c090 232a33 333d4a 4a5a6a 7b8b9c b4c0c8 94a4a4 b41010 e6eeee 2e6aa8"


def _atlas():
    img = np.full((128, 128), 3, "uint8")
    a = img[:64, :64]                                   # deck planks, long down v, a joint every quarter tile
    for i in range(8):
        b = a[:, i * 8:(i + 1) * 8]
        b[:] = 4 + i % 2
        b[:, 0] = 1
        b[:, 1] = 6
        b[:, 6:] = 3
        b[(i * 17 + 9) % 64] = 1                        # butt joints
        b[20:44, 3] = 5
    a[::16] = np.where(a[::16] == 1, 1, 3)
    t = img[:32, 64:]                                   # timber, grain along u
    rows = [3] * 6 + [4] * 5 + [3] * 7 + [2] + [3] * 6 + [4] * 4 + [3] * 3
    for y, tone in enumerate(rows):
        t[y] = tone
    for y, x0, x1, tone in ((5, 8, 36, 5), (11, 32, 60, 2), (18, 4, 26, 2), (24, 36, 62, 5), (29, 12, 40, 2)):
        t[y, x0:x1] = tone
    i = img[32:64, 64:96]                               # iron, with bolt heads
    i[:] = 8
    i[::8] = 7
    i[:, ::16] = 7
    for y in (4, 12, 20, 28):
        for x in (4, 20):
            i[y:y + 3, x:x + 3] = 10
            i[y + 1, x + 1] = 11
    e = img[32:64, 96:]                                 # end grain
    for y in range(32):
        for x in range(32):
            e[y, x] = 2 + int(min(3, abs(math.hypot(x - 15.5, y - 15.5) / 5)))
    img[64:96, 64:96] = 2                               # shadowed timber
    img[64:96:8, 64:96] = 1
    img[64:96, 96:] = 14
    img[64:96:10, 96:] = 11
    ch = img[64:80, :64]                                # chain links on transparency
    ch[:] = 0
    for k in range(8):
        x = k * 8
        if k % 2:
            ch[3:13, x + 1:x + 7] = 10
            ch[6:10, x + 3:x + 5] = 0
            ch[3:5, x + 1:x + 7] = 11
        else:
            ch[6:10, x:x + 8] = 10
            ch[6:7, x:x + 8] = 11
    return img


class Shape:
    """One of the bridge's five shapes, drawn for the west leaf in tiles from the prop's origin, y 0 at the
    street. mirror=True gives the east leaf, with the winding put right again."""

    def __init__(self, mirror=False, turned=False):
        self.faces, self.mirror, self.turned = [], mirror, turned

    def quad(self, region, corners, uvs, normal):
        x0, y0, w, h = ATLAS[region]
        q = [((-x if self.mirror else x), y, z) for x, y, z in corners]
        n = (-normal[0] if self.mirror else normal[0], normal[1], normal[2])
        uv = [((x0 + u * w) / 128, (y0 + v * h) / 128) for u, v in uvs]
        if self.mirror:
            q, uv = q[::-1], uv[::-1]
        if self.turned:
            # The east leaf's chain node is turned a quarter turn in Platinum's model, which is why its own
            # chain vertices have x and z swapped. Drawing in town coordinates and turning here keeps the
            # rigging readable in the source.
            q = [(z, y, -x) for x, y, z in q]
            n = (n[2], n[1], -n[0])
        self.faces.append([(q[i], uv[i], n) for i in range(4)])

    def box(self, region, x0, y0, z0, x1, y1, z1, top=None):
        """An axis-aligned beam or block. The grain runs along whichever side is longest on each face, near enough
        at this size, and the ends take end grain."""
        f, e = [(0, 0), (0, 1), (1, 1), (1, 0)], "end" if region == "timber" else region
        self.quad(top or region, [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)], f, UP)
        self.quad("dark" if region == "timber" else region,
                  [(x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1)], f, (0, -1, 0))
        self.quad(region, [(x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1)], f, (0, 0, 1))
        self.quad(region, [(x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0)], f, (0, 0, -1))
        self.quad(e, [(x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0)], f, (1, 0, 0))
        self.quad(e, [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], f, (-1, 0, 0))

    def beam(self, region, a, b, r):
        d, u, v, n = P._basis(a, b)
        neg = lambda q: tuple(-k for k in q)  # noqa: E731
        pt = lambda q, s, t: tuple(q[i] + (s[i] + t[i]) * r for i in range(3))  # noqa: E731
        for s, t in ((u, v), (v, neg(u)), (neg(u), neg(v)), (neg(v), u)):
            self.quad(region, [pt(a, s, t), pt(a, s, neg(t)), pt(b, s, neg(t)), pt(b, s, t)],
                      [(0, 0), (0, .3), (min(1, n / 4), .3), (min(1, n / 4), 0)], s)
        for q, sgn in ((a, -1), (b, 1)):
            c = [pt(q, s, t) for s, t in ((u, v), (v, neg(u)), (neg(u), neg(v)), (neg(v), u))]
            self.quad("end" if region == "timber" else region, c if sgn > 0 else c[::-1],
                      [(0, 0), (0, 1), (1, 1), (1, 0)], tuple(sgn * k for k in d))

    def chain(self, a, b):
        d, u, v, n = P._basis(a, b)
        for s in (u, v):
            pt = lambda q, k, s=s: tuple(q[i] + s[i] * k for i in range(3))  # noqa: E731
            self.quad("chain", [pt(a, .09), pt(a, -.09), pt(b, -.09), pt(b, .09)],
                      [(0, 0), (0, 1), (1, 1), (1, 0)], UP)


def _leaf(mirror):
    """The five shapes by Platinum's own indices: 0 the chains, 1 the pivot caps, 2 the overhead arms, 3 the deck,
    4 the towers. Each keeps the original's extent, except the arms, which stay shortened as the earlier patch
    left them -- Platinum's ran out over the library street."""
    s = [Shape(mirror, turned=mirror and i == 0) for i in range(5)]
    chains, caps, arms, deck, towers = s
    # deck: planks with an edge, beams and bearers underneath, iron straps, a low rail you can see the player over
    deck.box("timber", -1.55, -.30, -2.75, 1.5, .12, 2.75, top="plank")
    for z in (-2.45, 0, 2.45):
        deck.box("dark", -1.5, -.48, z - .13, 1.5, -.28, z + .13)
    for x in (-1.2, -.2, .8, 1.38):
        deck.box("dark", x - .09, -.44, -2.6, x + .09, -.28, 2.6)
    deck.box("iron", 1.42, -.34, -2.75, 1.52, .19, 2.75)            # the meeting edge
    for z in (-2.52, 2.52):
        for x in (-1.35, -.45, .45, 1.28):
            deck.box("pale", x - .06, .10, z - .06, x + .06, .60, z + .06)
            deck.box("iron", x - .09, .02, z - .09, x + .09, .10, z + .09)
        deck.beam("pale", (-1.42, .63, z), (1.34, .63, z), .055)
        deck.beam("pale", (-1.35, .34, z), (1.28, .34, z), .026)
        deck.box("iron", 1.18, .0, z - .10, 1.42, .22, z + .10)     # chain lug
    for z in (-1.8, 0, 1.8):
        deck.beam("iron", (-1.58, -.10, z - .7), (-1.58, -.10, z + .7), .10)
    # towers: posts with straps, landward braces, a cross beam, and knee braces. Nothing crosses above the deck
    # below the beam, because the rival scene plays under it.
    for z in (-3.0, 3.0):
        towers.box("timber", -2.04, -.05, z - .26, -1.52, 4.32, z + .26)
        for y in (.30, 4.02):
            towers.box("iron", -2.07, y, z - .29, -1.49, y + .08, z + .29)
        towers.beam("timber", (-2.68, .10, z), (-1.86, 2.45, z), .15)
        towers.box("timber", -2.86, -.05, z - .18, -2.50, .30, z + .18)
        towers.beam("timber", (-1.78, 3.02, z), (-1.78, 3.72, z * .72), .09)
    towers.box("timber", -1.98, 3.58, -3.22, -1.58, 3.96, 3.22)
    for z in (-3.0, 3.0):
        towers.box("iron", -2.02, 3.54, z - .13, -1.54, 4.0, z + .13)
    # overhead arms, their cross beams and X brace, and iron counterweights at the back
    for z in (-2.44, 2.44):
        arms.box("timber", -3.58, 4.02, z - .19, .68, 4.28, z + .19)
        for x in (-3.3, -1.78, .45):
            arms.box("iron", x - .05, 3.98, z - .23, x + .05, 4.32, z + .23)
        arms.box("timber", -3.58, 3.82, z - .22, -3.18, 4.02, z + .22)
        arms.box("iron", .48, 3.86, z - .10, .68, 4.10, z + .10)    # chain pin
    for x in (-3.35, -1.95):
        arms.box("timber", x - .13, 4.05, -2.44, x + .13, 4.25, 2.44)
    arms.beam("timber", (-3.30, 4.15, -2.35), (-2.0, 4.15, 2.35), .07)
    arms.beam("timber", (-3.30, 4.15, 2.35), (-2.0, 4.15, -2.35), .07)
    # pivot caps and the axle the arms turn on
    caps.beam("iron", (-1.78, 4.32, -3.25), (-1.78, 4.32, 3.25), .09)
    for z in (-3.0, -2.44, 2.44, 3.0):
        caps.box("iron", -1.92, 4.20, z - .12, -1.64, 4.44, z + .12)
    # chains, pin to lug
    for z, z2 in ((-2.44, -2.52), (2.44, 2.52)):
        chains.beam("pale", (.58, 3.98, z), (1.30, .18, z2), .028)
        chains.chain((.58, 3.98, z), (1.30, .18, z2))
    return s


def bridge(side):
    """One animated leaf, rebuilt on Platinum's nodes."""
    rel = f"res/field/props/models/canalave_bridge_{side}.nsbmd"
    raw = C.stock_bytes(rel)
    model = nsbmd.parse_bmd(raw)["models"][0]
    nodes, sbc = model["nodes"], model["sbc"]
    pairs = nsbmd.shape_material_pairs(model)
    shapes = _leaf(mirror=side == "right")
    nv = nquad = 0
    allpos = []
    for shape, drawn in zip(model["shapes"], shapes):
        prims = []
        verts = []
        for face in drawn.faces:
            for (x, y, z), (u, v), n in face:
                pos = (round(x * 4096), round(y * 4096), round(z * 4096))
                allpos.append(pos)
                verts.append({"pos": pos, "uv": (round(u * 128 * 16), round(v * 128 * 16)),
                              "color": None, "normal": nsbmd.pack_normal(n)})
        prims.append((nsbmd.PRIM_QUAD, verts))
        cmds = nsbmd.encode_prims(prims)
        shape["dl"] = nsbmd.dl_pack(cmds)
        shape["flag"] = 5
        nv += len(verts)
        nquad += len(drawn.faces)
    for m in model["materials"]:
        m["orig_width"] = m["orig_height"] = 128
        # The materials keep Platinum's polygon attributes, ids included: with id 0 the renderer treated the
        # deck as an occluder and cut the south half of it away.
    info = model["info"]
    mn = [min(q[i] for q in allpos) for i in range(3)]
    mx = [max(q[i] for q in allpos) for i in range(3)]
    info.update(num_vertex=nv, num_polygon=nquad, num_triangle=0, num_quad=nquad,
                box_x=mn[0], box_y=mn[1], box_z=mn[2],
                box_w=mx[0] - mn[0], box_h=mx[1] - mn[1], box_d=mx[2] - mn[2])
    tex, pal = _bridge_picture()
    out = nsbmd.build_bmd([model], tex0=nsbtx.build([tex], [pal])[0x14:])
    back = nsbmd.parse_bmd(out)["models"][0]
    assert back["nodes"] == nodes and back["sbc"] == sbc, f"{side}: the bridge's nodes or SBC moved"
    assert nsbmd.shape_material_pairs(back) == pairs, f"{side}: a shape changed node or material"
    assert [q["name"] for q in back["shapes"]] == [q["name"] for q in model["shapes"]]
    return out


def _bridge_picture():
    img = _atlas()
    return ({"name": "bridge", "fmt": 3, "w": 128, "h": 128, "c0": 1,
             "data": (img[:, ::2] | img[:, 1::2] << 4).astype("uint8").tobytes()},
            {"name": "bridge_pl", "colors": [nsbtx.bgr555(c) for c in kit.hexes(PALETTE)], "pltt4": 0})


def prop_textures():
    """Prop texture set 011 with the bridge's picture replaced and the library's roof redrawn, and nothing else touched.

    The game binds a prop's textures from this set and never looks at the picture embedded in the prop, which took
    a missing deck to find out. I checked every model in prop_model_set_011: the two bridge leaves are the only
    ones that name 'bridge'.
    """
    path = C.ROOT / "res/field/props/texture_sets/prop_texture_set_011.nsbtx"
    old = nsbtx.parse(path.read_bytes())
    tex, pal = _bridge_picture()
    texs = [_house_roof(t, old) if t["name"] == "c2_h01" else _library_roof(t, old) if t["name"] == "c2_s02_a" else tex if t["name"] == "bridge" else t
            for t in old["textures"]]
    pals = [pal if q["name"] == "bridge_pl" else q for q in old["palettes"]]
    assert tex in texs and pal in pals
    return path, nsbtx.build(texs, pals)


def _library_roof(t, old):
    """The library's roof, redrawn in its corner of c2_s02_a. Only prop_model_030 names that picture.

    Platinum filled the roof with flat cyan bands, because the DS camera never saw it from as far above as ours
    does. The walls, windows and doors in the rest of the atlas aren't touched, and the shape doesn't move; the
    roof corner gets slate tiles at the houses' scale, a dark ridge and a darker eave, and the gold finials stay, seated on the darker ridge.
    """
    pal = next(q["colors"] for q in old["palettes"] if q["name"] == "c2_s02_a_pl")
    img = np.array(nsbtx.decode(t, pal)[1], "uint8")
    for y in range(32):
        course = y // 4
        for x in range(24):
            img[y, x] = 5 if y % 4 == 3 else 4 if (x + course * 2) % 4 == 0 else 1 if y % 4 == 0 and x % 4 == 2 else 2
    img[:2, :24] = 5                                    # ridge
    img[29:32, :24] = 5                                 # eave
    return {**t, "data": (img[:, ::2] | img[:, 1::2] << 4).astype("uint8").tobytes()}


def _house_roof(t, old):
    """The blue-roofed houses' roof in its corner of c2_h01, which only prop_model_027 names. Platinum's glossy
    stripes and white zigzag become the library's slate tiles, in the houses' own blue."""
    pal = next(q["colors"] for q in old["palettes"] if q["name"] == "c2_h01_pl")
    img = np.array(nsbtx.decode(t, pal)[1], "uint8")
    for y in range(32):
        course = y // 4
        for x in range(16):
            img[y, x] = 5 if y % 4 == 3 else 5 if (x + course * 2) % 4 == 0 else 7 if y % 4 == 0 and x % 4 == 2 else 8 if course % 2 else 6
    img[:2, :16] = 5
    img[29:32, :16] = 5
    return {**t, "data": (img[:, ::2] | img[:, 1::2] << 4).astype("uint8").tobytes()}


def main():
    check = "--check" in sys.argv[1:]
    out = {}
    with C.locked():
        blob, shared, films = C.texture_set("015", P.textures(), "cvp_", retire=RETIRED)
        anim = C.moving_pictures(films, "cvp_")
        blob, defs, films = C.texture_set("015", textures(), "cvs_", base=blob)
        anim = C.moving_pictures(films, "cvs_", anim)
        # Each call guesses materials for the other prefix, and a guess is lit, so our own lamp glass has to
        # win back over the shared call's guess or the bridge lamps go dark at night.
        defs = {**defs, **shared, **{k: v for k, v in defs.items() if k.startswith("cvs_")}}
        used = sum(nsbtx.vram_usage(nsbtx.parse(blob)))
        assert used <= 115 * 1024, f"shared set 015 is {used} bytes; Canalave stopped loading at 148480"
        out[C.ROOT / C.SETS.format("015")] = blob
        out[kit.ANIMATIONS] = anim
        for map_id in CHUNKS:
            out[C.ROOT / C.DATA.format(map_id)] = town(map_id, defs)
        path, blob = prop_textures()
        out[path] = blob
        C.write_or_check(out, check)
    C.write_or_check({C.ROOT / f"res/field/props/models/canalave_bridge_{s}.nsbmd": bridge(s)
                      for s in ("left", "right")}, check)


if __name__ == "__main__":
    main()
