#!/usr/bin/env python3
"""Build the Mistral's three cutaway decks, collision and shared pixel art.

Run with Python 3 + Pillow. No ROM or extracted game files required.
"""
import argparse
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'tools/iridium'), str(ROOT / 'tools/lake_verity')]
import build_canalave as bc
import mapdata
import nsbmd
import nsbtx
from build_canalave_spiral_tower import flat_plate, sloped_x_plate

MODELS = ROOT / 'res/field/mapmodels'
# Rectangular floor coordinates are half-open. Heights are relative to deck.
COLORS = {
    'indigo': '#1c2949', 'navy': '#303f66', 'teal': '#138789', 'gold': '#dc923f',
    'bronze': '#9e5228', 'honey': '#ffe698', 'ivory': '#fff1d0', 'pearl': '#e2cfae',
    'cherry': '#893230', 'wine': '#531f34', 'velvet': '#bd3947', 'wood': '#814330',
    'leather': '#cd7142', 'umber': '#522e2d', 'ink': '#15182c', 'white': '#fffdf5',
    'aqua': '#62e1cf', 'jade': '#197258', 'mint': '#71c35f', 'leaf': '#399553',
    'sea': '#28759a', 'red': '#fa6651',
}


def art():
    """Original 4-bit tiles. Warm interiors share Mediterranean blue sea views."""
    tiles = {}
    def canvas(name, w, h, paint):
        tiles[name] = Image.new('RGB', (w, h), paint)
        return ImageDraw.Draw(tiles[name])
    canvas('paint', 8, 8, '#ffffff')
    # Solid 8x8 swatches for RTC-lit exterior hull/trim (DS lights override vertex color).
    for k in ('indigo', 'navy', 'gold', 'ivory', 'pearl', 'cherry', 'wood', 'white', 'sea', 'aqua'):
        canvas('ext_' + k, 8, 8, COLORS[k])
    d = canvas('teak', 64, 64, '#934e35')
    for j in range(8):
        y = 8*j
        d.rectangle((0, y, 63, y+6), ['#c5814d','#d5905b','#c27b4e'][j%3])
        d.line((0,y,63,y), '#e8a76e')
        x = (j*21) % 64
        d.line((x,y,x,y+6), '#a85b39')
        for i in range(5):
            u = (j*17+i*23)%64
            v = y+2+(i+j)%5
            d.line((u,v,u+3+(i*7)%10,v), ['#b57244','#e2a266'][i%2])
    d = canvas('marble', 64, 64, '#cab798')
    for x in (0,32):
        for y in (0,32):
            d.rectangle((x,y,x+30,y+30),'#f5e4c6')
            d.line([(x,y+30),(x,y),(x+30,y)],'#fff6dc')
            d.line([(x+4,y+26),(x+7,y+21),(x+16,y+17),(x+25,y+5)],'#e6d6b0')
            d.line((x+17,y+9,x+15,y+14),'#e6d6b0')
    d = canvas('view', 128, 64, '#57b8ee')
    for i,c in enumerate(['#69ccff','#8ae1ff','#b4eeff','#d5f5ff','#e5ffff']):
        d.rectangle((0,7+i*6,127,12+i*6),c)
    for x,y in ((2,21),(71,10),(114,24)):
        for a,b,r in ((0,2,4),(6,-1,6),(13,-4,8),(22,1,5),(28,2,4)):
            d.ellipse((x+a-r,y+b-r,x+a+r,y+6),'#fffade')
    for i,c in enumerate(['#2b82bc','#3299ca','#39b4d8','#37cad8']):
        d.rectangle((0,36+i*7,127,42+i*7),c)
    for i in range(64):
        x,y = (i*41)%128, 37+((i*17)%27)
        d.line((x,y,x+(i*13)%9,y),'#b4eeff')
    tiles['sky'] = tiles['view'].transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    tiles['coast'] = tiles['view'].copy()
    d = ImageDraw.Draw(tiles['coast'])
    d.polygon([(0,30),(8,23),(18,27),(25,26),(41,32),(63,35),(76,29),(86,31),(110,24),(128,31),(128,38),(0,38)],'#3299ca')
    d.polygon([(0,33),(18,30),(40,37),(55,37),(79,35),(92,36),(114,29),(128,32),(128,39),(0,39)],'#2b82bc')
    tiles['sail'] = tiles['view'].copy()
    d = ImageDraw.Draw(tiles['sail'])
    d.polygon([(45,44),(55,44),(55,32)],'#399553')
    d.polygon([(57,44),(63,44),(57,36)],'#fffade')
    d.polygon([(44,45),(65,45),(61,48),(47,48)],'#254066')
    d = canvas('rose',128,128,'#ff00ff')
    for r,c in [(63,'#ffdf8a'),(61,'#b87439'),(58,'#244568'),(47,'#ffdf8a'),(45,'#162944')]:
        d.ellipse((64-r,64-r,64+r,64+r),fill=c)
    for n in range(32):
        angle=n*math.pi/16
        def point(a,r):
            return 64+round(math.cos(a)*r),64+round(math.sin(a)*r)
        d.line([point(angle,49),point(angle,56 if n%4==0 else 53)],'#ffdf8a',2)
    for i in (1,3,5,7,0,2,4,6):
        angle=i*math.pi/4
        for side,col in ((1,'#b87439'),(-1,'#fff2ba')):
            d.polygon([(64,64),point(angle,36 if i%2 else 53),point(angle+side*math.pi/4,13)],col)
    d.ellipse((58,58,70,70),'#6cd8dc','#162944',2)
    d = canvas('chart',64,64,'#68bcbf')
    for i in range(0,64,8):
        d.line((i,0,i,63),'#49a6bc')
        d.line((0,i,63,i),'#49a6bc')
    for p in [[(0,0),(36,0),(28,10),(26,20),(12,23),(9,40),(0,39)],[(63,63),(63,21),(52,32),(48,50),(20,58),(14,63)]]:
        d.polygon(p,'#f0d795','#b69e6b')
    d.line([(2,21),(13,14),(12,6),(22,3)],'#7caf81',4)
    for i in range(12):
        x,y = 14+i*3, 17+int(math.sin(.36*i)*12)+2*i
        d.rectangle((x,y,x+1,y+1),'#b73345')
    d = canvas('radar',64,32,'#132b42')
    for r in (3,8,13):
        d.ellipse((17-r,16-r,17+r,16+r),outline='#23816e')
    d.polygon([(17,16),(6,9),(15,3)],'#2fc4a1')
    for y,x in [(6,45),(12,58),(18,55),(25,43)]:
        d.rectangle((36,y,x,y+1),'#87e7be')
    d = canvas('keys',64,16,'#fff7da')
    for i in range(16):
        d.line((4*i,0,4*i,15),'#53404c')
        if i%7 not in (0,3):
            d.rectangle((4*i-1,0,4*i+1,9),'#13162e')
    d = canvas('swell',128,128,'#13557e')
    for row in range(0,128,4):
        d.line((0,row,127,row), '#185d84')
    for i in range(82):
        x,y = (i*43)%128, (i*17+int(7*math.cos(i)))%128
        c = ['#287ba0','#226a94','#328bb0','#1d638a'][i%4]
        d.line([(x,y),(x+6,y),(x+9,y-2),(x+12,y-2)],c,2)
        if i%7==0:
            d.line((x+4,y+3,x+9,y+3),'#64bbcd')
    # Crisp 64x32 brass-framed stairwell floor plaques (UP = navy/gold, DOWN = wine/gold).
    glyphs = {
        '1': ['..#..','.##..','..#..','..#..','..#..','..#..','.###.'],
        '2': ['.###.','#...#','....#','..##.','.#...','#....','#####'],
        '3': ['.###.','#...#','....#','..##.','....#','#...#','.###.'],
        'F': ['#####','#....','#....','####.','#....','#....','#....'],
        'U': ['..#..','.###.','#####','..#..','..#..','..#..','..#..'],
        'D': ['..#..','..#..','..#..','..#..','#####','.###.','..#..'],
    }
    def sign(name, up, label):
        bg = '#162944' if up else '#3a182d'
        inner = '#223b60' if up else '#52223d'
        sd = canvas(name, 64, 32, '#9e5228')
        sd.rectangle((1,1,62,30), '#dc923f')
        sd.rectangle((2,2,61,29), '#ffe698')
        sd.rectangle((3,3,60,28), bg)
        sd.rectangle((5,5,58,26), inner)
        # Draw bold arrow + floor label at 2x pixel scale with drop shadow.
        seq = [('U' if up else 'D', 9, '#ffe698'), (label[0], 29, '#fffdf5'), (label[1], 43, '#fffdf5')]
        for ch, ox, col in seq:
            for r, row in enumerate(glyphs[ch]):
                for c, bit in enumerate(row):
                    if bit == '#':
                        px, py = ox + c*2, 9 + r*2
                        sd.rectangle((px+1, py+1, px+2, py+2), '#0d1424')
                        sd.rectangle((px, py, px+1, py+1), col)
    sign('sign_2f_up', True, '2F')
    sign('sign_1f_dn', False, '1F')
    sign('sign_3f_up', True, '3F')
    sign('sign_2f_dn', False, '2F')
    return tiles


class Deck:
    """Baked face lighting keeps brass highlights and cabin colours stable at night."""
    def __init__(self, n, tiles):
        self.n = n
        self.tiles = tiles
        self.meshes = {}
        self.grid = [[0.0]*32 for _ in range(32)]
        self.slopes = []
        self.block_north = set()
        self.cells = {(x,z) for x in range(7,25) for z in range(11,23)}
        if self.n == 1:
            self.cells.update([(15,23),(16,23)])

    def block(self,x,z,w=1,d=1):
        self.cells.difference_update((i,j) for i in range(x,x+w) for j in range(z,z+d))

    def face(self, paint, pts, u=1, v=1, shade=1, ext=False):
        if ext and paint not in self.tiles and ('ext_' + paint) in self.tiles:
            tex = 'ext_' + paint
            key = tex
            rgb = (255, 255, 255)
        else:
            tex = paint if paint in self.tiles else 'paint'
            key = (tex + '_ext') if ext else tex
            rgb = bytes.fromhex(COLORS.get(paint,'#ffffff')[1:])
        me = self.meshes.setdefault(key,dict(material=key,positions=[],colors=[],uvs=[],quads=[]))
        k = len(me['positions'])
        me['positions'].extend((x,y-1,z) for x,y,z in pts)
        me['colors'].extend([tuple(round(c*shade) for c in rgb)]*4)
        me['uvs'].extend([(0,0),(0,v),(u,v),(u,0)])
        me['quads'].append((k,k+1,k+2,k+3))

    def flat(self,c,x,z,w,d,y=.015,repeat=1,ext=False):
        self.face(c,[(x,y,z),(x,y,z+d),(x+w,y,z+d),(x+w,y,z)],repeat,repeat,ext=ext)

    def front(self,c,x,y,z,w,h,ext=False):
        self.face(c,[(x,y+h,z),(x,y,z),(x+w,y,z),(x+w,y+h,z)],ext=ext)

    def box(self,c,x,y,z,w,h,d,top=None,ext=False):
        a,b,e = x+w,y+h,z+d
        self.flat(top or c,x,z,w,d,b,ext=ext)
        self.face(c,[(x,b,e),(x,y,e),(a,y,e),(a,b,e)],shade=.81,ext=ext)
        self.face(c,[(x,b,z),(x,y,z),(x,y,e),(x,b,e)],shade=.66,ext=ext)
        self.face(c,[(a,b,e),(a,y,e),(a,y,z),(a,b,z)],shade=.70,ext=ext)

    def hull(self):
        # Keep the cutaway silhouette visible right to the edges of widescreen.
        # Broad water sheets avoid spending the polygon budget on inaccessible sea.
        for x in range(-8,40,8):
            for z in range(-6,42,8):
                self.flat('swell',x,z,8,8,-2.16,repeat=2)
        # Port and starboard outdoor walkways, stanchions and transverse bow rails.
        # Everything outside the cabin walls uses ext=True so it darkens at night.
        for x, rail, cap_x in ((5.8, 5.96, 5.96), (25.0, 26.04, 25.0)):
            self.box('indigo',x,-2.12,10,1.2,1.92,13.55,top='teak',ext=True)
            self.flat('teak',x,10,1.2,13.50,-.17,repeat=2,ext=True)
            for y in (-.14,.22,.55):
                self.box('gold' if y<0 else 'pearl',rail-.04,y,10,.08,.075,13.5,top='ivory',ext=True)
                # Transverse north bow-cap rail connecting outer rail to cabin bulkhead.
                self.box('gold' if y<0 else 'pearl',cap_x,y,9.96,1.04,.075,.08,top='ivory',ext=True)
            for z in range(10,24,2):
                self.box('pearl',rail-.07,-.19,z,.14,.90,.14,top='white',ext=True)
            self.box('pearl',6.52 if x<10 else 25.34,-.19,9.96,.14,.90,.14,top='white',ext=True)
        # Continuous hull bands and portholes below the cabin on all decks.
        for y,h,c in [(-2.12,.37,'cherry'),(-1.75,1.09,'indigo'),(-.66,.13,'gold'),(-.53,.46,'ivory')]:
            self.front(c,5.8,y,23.56,20.4,h,ext=True)
        for x,w in ((5.8, 9.2), (17.0, 9.2)):
            self.front('wood',x,-.09,23.56,w,.2,ext=True)
        if self.n > 1:
            self.front('wood',15,-.09,23.56,2,.2,ext=True)
        portholes = (6.8,8.7,10.6,12.5,14.4,17.6,19.5,21.4,23.3,25.2) if self.n==1 else (6.8,8.7,10.6,12.5,14.4,16.0,17.6,19.5,21.4,23.3,25.2)
        for x in portholes:
            for r,c in [(.36,'gold'),(.27,'sea')]:
                for j in range(0,8,2):
                    z = 23.58 if r>.3 else 23.61
                    self.face(c,[(x,-1.18,z)]+[(x+math.cos(a*math.pi/4)*r,-1.18+math.sin(a*math.pi/4)*r,z) for a in range(j,j+3)],ext=True)
            self.front('aqua',x-.11,-1.12,23.63,.22,.08,ext=True)

        self.box('navy',5.8,-2.11,9.3,20.4,1.83,.75,top='ivory',ext=True)

    def _register_stair_slope(self, bay_x, east, h_end):
        """Register walkable sloped BDHC across the 3-tile flight + 1-tile warp arrival pocket."""
        pocket_x = (bay_x + 3) if east else (bay_x - 1)
        for z in (11, 12):
            for x in range(bay_x, bay_x + 3):
                self.grid[z][x] = None
            self.grid[z][pocket_x] = None
        h_left, h_right = (0.0, h_end) if east else (h_end, 0.0)
        self.slopes.append(sloped_x_plate(float(bay_x), 11.0, float(bay_x + 3), 13.0, h_left, h_right))
        self.slopes.append(flat_plate(float(pocket_x), 11.0, float(pocket_x + 1), 13.0, h_end))
        # Block sideways stepping through the south stair balustrade from z=13 <-> z=12.
        for x in range(bay_x, bay_x + 3):
            self.block_north.add((x, 13))

    def stairs_up(self, bay_x, side, sign_tex):
        """Walkable 3D side-view ascending staircase rising smoothly from y=0 to y=1.50."""
        east = (side == 'east')
        self._register_stair_slope(bay_x, east, 1.54)
        entry_x = bay_x - 1 if east else bay_x + 3
        # Gold-bordered landing runner with directional chevron pointing onto step 1.
        self.flat('umber', entry_x+.08, 11.12, .84, 1.76, .016)
        self.flat('gold', entry_x+.13, 11.17, .74, 1.66, .024)
        self.flat('indigo', entry_x+.19, 11.23, .62, 1.54, .032)
        cx = entry_x + .50
        s = 1 if east else -1
        for cz in (11.58, 12.42):
            self.face('honey', [
                (cx - s*.18, .042, cz - .22),
                (cx + s*.22, .042, cz),
                (cx - s*.18, .042, cz + .22),
                (cx - s*.04, .042, cz),
            ])
        # 6 rising 3D steps matching the 0.50/tile walkable BDHC slope (y=0 -> 1.50).
        steps = 6
        dx, dy = 2.94 / steps, 1.50 / steps
        for i in range(steps):
            x0 = (bay_x + i * dx) if east else (bay_x + 3.0 - (i + 1) * dx)
            y_top = (i + 1) * dy
            y_bot = i * dy
            self.box('wood', x0, 0, 11.12, dx, y_top, 1.76, top='wood')
            self.flat('velvet', x0+.02, 11.30, dx-.04, 1.40, y_top+.014)
            edge_x = x0 if east else (x0 + dx - .065)
            self.flat('gold', edge_x, 11.24, .065, 1.52, y_top+.022)
            # Visible vertical riser facing the room so every tread reads clearly in 3D.
            rx = (x0 - .006) if east else (x0 + dx + .006)
            self.face('cherry', [(rx, y_top, 11.30), (rx, y_bot, 11.30), (rx, y_bot, 12.70), (rx, y_top, 12.70)], shade=.78)
            self.face('gold', [(rx, y_top, 11.24), (rx, y_top-.06, 11.24), (rx, y_top-.06, 12.76), (rx, y_top, 12.76)])
        # Sloped diagonal mahogany stringer + gold trim + brass balusters & handrail.
        fx = bay_x if east else (bay_x + 3.0)
        tx = (bay_x + 2.92) if east else (bay_x + 0.08)
        for rz in (11.10, 12.92):
            self.face('wood', [(fx, .25, rz), (fx, 0, rz), (tx, 0, rz), (tx, 1.76, rz)], shade=.88 if rz>12 else .65)
            self.face('gold', [(fx, .33, rz+.012), (fx, .23, rz+.012), (tx, 1.70, rz+.012), (tx, 1.80, rz+.012)])
            # Recessed navy-and-gold wainscoting panels on the visible south under-stair wall.
            if rz > 12:
                for p0, p1, ph in ((.22, .52, .42), (.58, .92, .86)):
                    ax = fx + (tx - fx) * p0
                    bx = fx + (tx - fx) * p1
                    xlo, xhi = min(ax, bx), max(ax, bx)
                    self.front('gold', xlo, .12, rz+.010, xhi-xlo, ph)
                    self.front('navy', xlo+.06, .18, rz+.015, xhi-xlo-.12, ph-.12)
                    self.front('indigo', xlo+.10, .22, rz+.020, xhi-xlo-.20, ph-.20)
            # Sloped golden handrail and balusters climbing alongside the steps.
            top_h = 2.28 if rz > 12 else 2.20
            self.face('gold', [(fx, .86, rz+.015), (fx, .76, rz+.015), (tx, top_h, rz+.015), (tx, top_h+.10, rz+.015)])
            self.face('honey', [(fx, .90, rz+.018), (fx, .84, rz+.018), (tx, top_h+.08, rz+.018), (tx, top_h+.14, rz+.018)])
            for j in range(1, 6):
                bx = fx + (tx - fx) * (j / 6.0)
                by = 0.25 + 1.50 * (j / 6.0)
                self.box('bronze', bx-.04, by, rz-.04, .08, .50, .08, top='honey')
            # Foot and top newel posts with glowing brass finials.
            self.box('wood', fx-.09, 0, rz-.09, .18, .88, .18, top='gold')
            self.box('honey', fx-.07, .88, rz-.07, .14, .12, .14, top='ivory')
            if rz > 12:
                self.box('wood', tx-.09, 1.50, rz-.09, .18, .92, .18, top='gold')
                self.box('honey', tx-.07, 2.42, rz-.07, .14, .12, .14, top='ivory')
        # Upper deck portal doorway recessed cleanly at the outer bulkhead.
        px = (bay_x + 2.92) if east else bay_x
        self.box('ink', px, 1.50, 11.14, .08, 1.90, 1.72, top='gold')
        # Prominent brass-framed floor plaque on the north bulkhead clearly above the handrail.
        self.box('gold', bay_x+.24, 2.48, 11.06, 2.52, 1.00, .10, top='honey')
        self.front(sign_tex, bay_x+.30, 2.53, 11.18, 2.40, .90)

    def stairs_down(self, bay_x, side, sign_tex):
        """Walkable 3D sunken descending stairwell sloping smoothly from y=0 down to y=-1.35."""
        east = (side == 'east')
        self._register_stair_slope(bay_x, east, -1.35)
        entry_x = bay_x - 1 if east else bay_x + 3
        # Gold-bordered landing runner with directional chevron pointing into the descent.
        self.flat('umber', entry_x+.08, 11.12, .84, 1.76, .016)
        self.flat('gold', entry_x+.13, 11.17, .74, 1.66, .024)
        self.flat('wine', entry_x+.19, 11.23, .62, 1.54, .032)
        cx = entry_x + .50
        s = 1 if east else -1
        for cz in (11.58, 12.42):
            self.face('honey', [
                (cx - s*.18, .042, cz - .22),
                (cx + s*.22, .042, cz),
                (cx - s*.18, .042, cz + .22),
                (cx - s*.04, .042, cz),
            ])
        # Recessed stairwell pit walls and deep shadowed under-deck floor.
        self.flat('ink', bay_x, 11.04, 3.0, 1.94, -1.70)
        self.front('indigo', bay_x, -1.70, 11.06, 3.0, 1.72)
        end_x = (bay_x + 2.98) if east else (bay_x + 0.02)
        self.face('ink', [(end_x, 0, 11.06), (end_x, -1.70, 11.06), (end_x, -1.70, 12.94), (end_x, 0, 12.94)])
        # 6 descending 3D steps matching the -0.45/tile walkable BDHC slope (y=0 -> -1.35).
        steps = 6
        dx, dy = 2.94 / steps, 0.225
        for i in range(steps):
            x0 = (bay_x + .02 + i * dx) if east else (bay_x + 2.98 - (i + 1) * dx)
            y_top = -0.14 - i * dy
            shade = max(0.38, 0.94 - i * 0.11)
            self.face('wood', [(x0, y_top, 11.12), (x0, y_top, 12.88), (x0+dx, y_top, 12.88), (x0+dx, y_top, 11.12)], shade=shade)
            self.face('velvet', [(x0+.02, y_top+.012, 11.30), (x0+.02, y_top+.012, 12.70), (x0+dx-.02, y_top+.012, 12.70), (x0+dx-.02, y_top+.012, 11.30)], shade=shade)
            edge_x = (x0 + dx - .055) if east else x0
            self.face('gold', [(edge_x, y_top+.02, 11.24), (edge_x, y_top+.02, 12.76), (edge_x+.055, y_top+.02, 12.76), (edge_x+.055, y_top+.02, 11.24)], shade=shade)
            # Vertical step drop face.
            rx = (x0 + dx) if east else x0
            self.face('umber', [(rx, y_top, 11.12), (rx, y_top-dy, 11.12), (rx, y_top-dy, 12.88), (rx, y_top, 12.88)], shade=shade*.75)
        # Level horizontal mahogany curb + brass safety balustrade around the 3 closed rims.
        for rz in (11.04, 12.90):
            self.box('wood', bay_x, 0, rz, 3.0, .14, .12, top='gold')
            self.box('gold', bay_x, .60, rz+.02, 3.0, .10, .08, top='honey')
            for j in range(6):
                bx = bay_x + .12 + j * .55
                self.box('bronze', bx-.035, .14, rz+.02, .07, .46, .07, top='honey')
        # Outer end safety rail + corner newel posts.
        ox = (bay_x + 2.88) if east else bay_x
        self.box('wood', ox, 0, 11.04, .12, .14, 1.98, top='gold')
        self.box('gold', ox+.02, .60, 11.06, .08, .10, 1.94, top='honey')
        for cx in (bay_x + .04, bay_x + 2.84):
            for cz in (11.02, 12.88):
                self.box('wood', cx, 0, cz, .14, .74, .14, top='gold')
                self.box('honey', cx+.02, .74, cz+.02, .10, .10, .10, top='ivory')
        # Prominent brass-framed DOWN floor plaque on the north bulkhead directly behind pit.
        self.box('gold', bay_x+.24, 1.62, 11.06, 2.52, 1.12, .10, top='honey')
        self.front(sign_tex, bay_x+.30, 1.68, 11.18, 2.40, 1.00)

    def room(self):
        self.hull()
        floor_tex = 'teak' if self.n != 2 else 'marble'
        # Pit tiles on upper decks stay open so the sunken descending stairwell is truly 3D.
        pit_x = {22, 23, 24} if self.n == 2 else {7, 8, 9} if self.n == 3 else set()
        for x in range(7, 25):
            for z in (11, 12):
                if x not in pit_x:
                    self.flat(floor_tex, x, z, 1, 1, 0, repeat=.5)
        for x in range(7, 25, 2):
            for z in range(13, 23, 2):
                self.flat(floor_tex, x, z, 2, 2, 0)
        for x in [6.5,25]:
            self.box('wood',x,0,10.5,.5,.65,13,top='honey')
        if self.n == 1:
            for x in [7,17]:
                self.box('indigo',x,0,23,8,.32,.5,top='gold')
        else:
            # Continuous solid south cabin bulkhead on 2F/3F (no fake exterior exit door).
            self.box('indigo',7,0,23,18,.32,.5,top='gold')
        # A continuous gold line picks out the edge of the cabin.
        self.box('wood',6.5,0,10,19,3.7,1,top='indigo')
        self.flat('gold',6.6,10.18,18.8,.08,3.72)
        self.flat('navy',6.6,10.29,18.8,.55,3.72)
        for y,h,c in [(0,.2,'umber'),(.2,.65,'navy'),(.85,.1,'gold'),(3.24,.24,'navy'),(3.48,.12,'honey')]:
            self.front(c,6.5,y,11.02,19,h)
        stair_bays = {22} if self.n == 1 else {7, 22} if self.n == 2 else {7}
        for x in (7,10,13,16,19,22):
            if x in stair_bays:
                continue
            self.box('gold',x+.18,1,11.025,2.64,2.15,.09,top='honey')
            self.front(('coast','sky','view','sail','sky','coast')[(x-7)//3],x+.28,1.12,11.13,2.44,1.93)
            self.box('wood',x+.05,.87,11.09,2.90,.15,.2,top='ivory')
        for x in range(7,26,3):
            self.box('indigo',x-.15,0,11.03,.30,3.68,.25,top='gold')
            self.front('gold',x-.04,.03,11.30,.08,3.6)
            self.box('gold',x-.16,1.64,11.31,.32,.84,.25)
            self.front('honey',x-.12,1.73,11.58,.24,.66)
        # Boarding exit mat on 1F only (2F/3F connect purely via the 3D staircases).
        if self.n == 1:
            self.flat('indigo',15,23,2,.54,0)
            for x in (15.5,16.5):
                self.face('honey',[(x-.28,.035,23.10),(x,.035,23.48),(x+.28,.035,23.10),(x,.035,23.25)])
        if self.n == 1:
            self.stairs_up(22, 'east', 'sign_2f_up')
        elif self.n == 2:
            self.stairs_down(22, 'east', 'sign_1f_dn')
            self.stairs_up(7, 'west', 'sign_3f_up')
        else:
            self.stairs_down(7, 'west', 'sign_2f_dn')

    def build(self):
        events = json.loads((ROOT/f'res/field/maps/canalave_yacht_{self.n}f/events.json').read_text())
        perms = [[0x8000]*32 for _ in range(32)]
        for x,z in self.cells:
            perms[z][x] = 0
        for x,z in self.block_north:
            if (x,z) in self.cells:
                perms[z][x] = 0x32  # TILE_BEHAVIOR_BLOCK_NORTHWARD (stair railing barrier)
        for e in events['warp_events']:
            x,z = e['x'],e['z']
            assert (x,z) in self.cells
            if z == 23:
                perms[z][x] = 0x65  # TILE_BEHAVIOR_WARP_ENTRANCE_SOUTH (1F harbor exit)
            elif x == 24:
                perms[z][x] = 0x5E  # TILE_BEHAVIOR_WARP_STAIRS_EAST (NE stair summit/foot)
                assert perms[z][x+1] == 0x8000
            elif x == 7:
                perms[z][x] = 0x5F  # TILE_BEHAVIOR_WARP_STAIRS_WEST (NW stair summit/foot)
                assert perms[z][x-1] == 0x8000
            else:
                raise ValueError(e)
        free = self.cells.copy()
        for npc in events['object_events']:
            free.remove((npc['x'],npc['z']))
        reached = set()
        first_warp = events['warp_events'][0]
        todo = [(first_warp['x'], first_warp['z'])]
        while todo:
            x,z = todo.pop()
            if (x,z) in reached or (x,z) not in free:
                continue
            reached.add((x,z))
            for nx, nz in ((x+1,z),(x-1,z),(x,z+1),(x,z-1)):
                if (x, z) in self.block_north and nz < z:
                    continue
                if (nx, nz) in self.block_north and nz > z:
                    continue
                todo.append((nx, nz))
        assert reached==free, free-reached
        for item in events['bg_events']:
            assert (item['x'],item['z']) not in free
            assert (item['x'],item['z']+1) in reached
        # Ocean, window views, and outdoor hull/walkways respond to the RTC.
        # Cabin downlights keep the instruments, carpet and furnishings warm.
        exterior={'swell','view','sail','sky','coast'}
        def is_ext(k):
            return k in exterior or k.endswith('_ext') or k.startswith('ext_')
        for k,mesh in self.meshes.items():
            if is_ext(k):
                mesh['normals']=[(0,1,0)]*len(mesh['positions'])
        materials = [dict(name=k,texture='my_'+(k[:-4] if k.endswith('_ext') else k),
                          size=self.tiles[k[:-4] if k.endswith('_ext') else k].size,
                          polygon_attr=dict(cull='none',lights=2 if is_ext(k) else 0,fog=False)) for k in self.meshes]
        model = nsbmd.mesh_to_model(dict(name=f'Mistral_{self.n}F',materials=materials,meshes=list(self.meshes.values())),(0,0))
        bmd = nsbmd.build_bmd([model])
        assert len(bmd)<0x40000
        bdhc = mapdata.build_bdhc(bc.merge_non_overlapping_bdhc(self.grid, self.slopes))
        print(f'{self.n}F: {len(bmd)} model bytes, {len(free)} accessible tiles')
        return mapdata.pack(mapdata.write_permissions(perms),mapdata.write_props([]),bmd,mapdata.write_bdhc(bdhc))

    def disc(self,c,x,y,z,rx,rz=None,segments=12):
        rz = rz or rx
        def pt(a):
            return (x+rx*math.cos(a),y,z+rz*math.sin(a))
        for i in range(0,segments,2):
            self.face(c,[(x,y,z)]+[pt((i+j)*math.tau/segments) for j in range(3)])

    def rug(self,x,z,w,d,color):
        for j,(delta,c) in enumerate([(0,'umber'),(.06,'gold'),(.15,color),(.24,'honey'),(.29,color)]):
            self.flat(c,x+delta,z+delta,w-2*delta,d-2*delta,.01+j*.01)
        for a in (x+.49,x+w-.49):
            for b in (z+.49,z+d-.49):
                self.disc('gold',a,.063,b,.16,segments=4)

    def palm(self,x,z):
        self.block(x,z)
        x+=.5
        z+=.5
        self.disc('leather' if self.n!=2 else 'pearl',x+.02,.068,z+.13,.58,.48)
        self.disc('umber',x,.077,z+.09,.49,.43)
        self.box('pearl',x-.33,.07,z-.33,.66,.54,.66)
        self.box('gold',x-.4,.61,z-.4,.8,.11,.8,top='umber')
        self.box('jade',x-.09,.72,z-.09,.18,.62,.18)
        self.box('gold',x-.39,.63,z+.39,.78,.09,.035,top='honey')
        self.front('leather',x-.295,.15,z+.35,.59,.08)
        self.front('gold',x-.32,.45,z+.345,.64,.07)
        self.front('honey',x-.25,.14,z+.345,.12,.29)
        for i in range(9):
            a = i*math.tau/9
            dx,dz = math.cos(a),math.sin(a)
            h = 1.37+(i%3)*.28
            base = (x,.74,z+.10)
            tip = (x+dx*.8,h-.24,z+dz*.55)
            knee = (x+.39*dx,h,z+.24*dz)
            for sign,c in [(1,'mint' if i%2 else 'leaf'),(-1,'jade')]:
                side = (knee[0]+sign*.19*dz,h-.14,knee[2]-sign*.19*dx)
                self.face(c,[base,knee,tip,side])

    def lamp(self,x,z,y):
        self.disc('bronze',x,y+.02,z,.19)
        self.box('gold',x-.05,y,z-.05,.1,.46,.1)
        self.box('honey',x-.2,y+.46,z-.17,.4,.32,.34,top='ivory')
        self.box('gold',x-.21,y+.425,z-.18,.42,.05,.36)

    def shadow(self,x,z,w,d):
        # Two soft contact bands extending away from the windows.
        shade = 'pearl' if self.n==2 else 'leather'
        self.flat(shade,x-.12,z,w+.29,d+.25,.065)
        self.flat('wood' if self.n!=2 else 'bronze',x-.08,z,w+.16,d+.16,.07)

    def couch(self,x,z,w,color,facing='south'):
        self.block(x,z,w)
        self.shadow(x,z,w,.98)
        self.flat('umber',x-.06,z,w+.12,1.08,.078)
        self.box('wood',x,.08,z,w,.21,.98,top='gold')
        seam='jade' if color=='teal' else 'cherry'
        hi='aqua' if color=='teal' else 'red'
        for i in range(w):
            if facing == 'south':
                self.box(color,x+i+.02,.30,z+.12,.96,.21,.82)
                self.box(color,x+i+.02,.43,z+.04,.96,.52,.22,top='ivory')
                self.front(seam,x+i+.45,.68,z+.28,.10,.10)
                self.front('gold',x+i+.47,.72,z+.29,.06,.055)
                self.flat(seam,x+i+.03,z+.30,.94,.05,.525)
                self.flat(hi,x+i+.05,z+.82,.90,.055,.525)
            else:
                # North-facing banquette: seat cushion toward the table, backrest on south edge.
                self.box(color,x+i+.02,.30,z+.06,.96,.21,.74)
                self.box(color,x+i+.02,.43,z+.74,.96,.48,.22,top='ivory')
                self.flat(hi,x+i+.05,z+.10,.90,.06,.525)
                self.flat(seam,x+i+.03,z+.66,.94,.06,.525)
                self.front('gold',x+i+.46,.68,z+.97,.08,.06)
        for a in [x,x+w-.19]:
            self.box(color,a,.3,z+.04,.19,.39,.90,top='gold')

    def dining_table(self,x,z,w,d=2):
        # Draped white-linen dining table with walnut pedestal base and crimson runner.
        self.block(x,z,w,d)
        self.shadow(x+.06,z+.06,w-.12,d-.12)
        self.flat('umber',x+.02,z+.06,w-.04,d-.04,.078)
        self.box('wood',x+.42,.08,z+.38,w-.84,.36,d-.76)
        self.box('pearl',x+.08,.24,z+.10,w-.16,.54,d-.20,top='ivory')
        self.front('gold',x+.08,.26,z+d-.09,w-.16,.06)
        self.front('ivory',x+.10,.36,z+d-.09,w-.20,.38)
        self.flat('white',x+.12,z+.14,w-.24,d-.28,.795)
        self.flat('cherry',x+w/2-.36,z+.12,.72,d-.24,.81)
        self.flat('gold',x+w/2-.40,z+.12,.04,d-.24,.812)
        self.flat('gold',x+w/2+.36,z+.12,.04,d-.24,.812)
        self.lamp(x+w/2,z+d/2-.18,.82)
        for a in (x+.58,x+w-.58):
            for b in (z+.48,z+d-.48):
                self.disc('gold',a,.815,b,.33)
                self.disc('white',a,.828,b,.29)
                self.disc('leather',a,.84,b,.19)
                self.disc('honey',a,.852,b,.12)
                for i in (-1,1):
                    self.flat('gold',a+i*.39,b-.18,.045,.36,.815)

    def tea(self,x,z,w):
        self.block(x,z,w)
        self.shadow(x,z,w,.81)
        self.flat('umber',x,z,w,.87,.078)
        self.box('wood',x+.18,.07,z+.12,w-.36,.41,.57)
        self.box('gold',x,.48,z,w,.09,.84,top='ivory')
        for a in (x+.33,x+w-.33):
            self.disc('pearl',a,.59,z+.36,.24)
            self.box('white',a-.12,.6,z+.25,.24,.16,.24,top='wood')

    def counter(self,x,z,w,d=1):
        self.block(x,z,w,d)
        self.shadow(x,z,w,d)
        self.flat('umber',x-.1,z,w+.2,d+.11,.078)
        self.box('indigo',x+.08,.07,z+.09,w-.16,.85,d-.15)
        for a in range(w):
            self.front('gold',x+a+.145,.18,z+d-.04,.71,.58)
            self.front('navy',x+a+.19,.235,z+d-.02,.62,.47)
            self.front('indigo',x+a+.23,.275,z+d-.01,.54,.39)
            self.front('honey',x+a+.42,.45,z+d,.16,.06)
        self.box('gold',x,.91,z,w,.15,d,top='marble')

    def piano(self):
        # Curved grand piano with an open lid, visible strings, keyboard and score.
        dz = 1.0
        self.block(19,14,4,3)
        self.disc('wine',21,.07,14.5+dz,2.08,1.54)
        for x,z in [(19.55,15.6+dz),(22.43,15.6+dz),(20,13.35+dz)]:
            self.box('gold',x-.10,.08,z-.10,.2,.77,.2)
        curve = [(19.23,15.45+dz),(19.23,13.83+dz),(19.5,13.64+dz),(20.03,13.54+dz),
                 (20.78,13.57+dz),(21.22,13.87+dz),(21.66,14.15+dz),(22.45,14.38+dz),(22.72,15+dz),(22.72,15.45+dz)]
        for k,((x,z),(u,v)) in enumerate(zip(curve,curve[1:])):
            self.face('ink',[(x,.76,z),(u,.76,v),(u,1.12,v),(x,1.12,z)])
            self.face('gold',[(21,1.11,15.44+dz),(u,1.11,v),(x,1.11,z),(21,1.11,15.44+dz)])
            self.face('indigo' if k in (3,4) else 'ink',[(19.23,1.15,15.45+dz),(x,1.15+(x-19.23)*.19,z),
                      (u,1.15+(u-19.23)*.19,v),(19.23,1.15,15.45+dz)])
        self.flat('gold',19.25,15.39+dz,3.44,.055,1.29)
        self.box('ink',19.21,.77,15.41+dz,3.53,.27,.52)
        self.flat('keys',19.36,15.44+dz,3.22,.42,1.06)
        self.front('gold',19.32,.94,15.945+dz,3.31,.051)
        for i in range(1,16):
            if i%7 not in (0,3):
                self.box('ink',19.36+i*.20125-.047,1.07,15.44+dz,.10,.065,.24,top='navy')
        for x in (19.53,19.75,19.97):
            self.disc('honey',x,1.35,15.31+dz,.092,segments=4)
        self.flat('honey',19.43,15.871+dz,2.98,.04,1.062)
        self.box('ink',20.36,1.06,15.30+dz,1.24,.48,.11)
        for x in (20.42,21.01):
            self.front('ivory',x,1.10,15.43+dz,.52,.4)
            for i in range(3):
                self.front('wood',x+.08,1.2+i*.09,15.45+dz,.33,.03)
        self.box('gold',22.27,1.12,15.02+dz,.06,.60,.06)

    def salon(self):
        self.rug(13.3,12,5.4,10.99,'indigo')
        self.flat('rose',13.75,15.52,4.5,4.5,.078)
        self.rug(18.86,13.86,4.28,3.32,'wine')
        self.piano()
        self.counter(9,16,4)
        self.lamp(9.38,16.44,1.06)
        self.lamp(12.62,16.44,1.06)
        self.flat('wood',10.12,16.12,1.61,.76,1.08)
        for x in (10.17,10.94):
            self.flat('ivory',x,16.17,.72,.64,1.10)
            for i in range(4):
                self.flat('wood',x+.08,16.26+i*.13,.46,.04,1.115)
        for x in (9,20):
            self.couch(x,19,3,'teal')
            self.tea(x,21,3)
        self.rug(8.7,11.78,3.6,1.55,'wine')
        self.couch(9,12,3,'velvet')
        for x,z in ((8,12),(12,12),(19,11),(23,16),(8,21),(23,21)):
            self.palm(x,z)

    def dining(self):
        self.rug(14.25,14.55,3.5,8.45,'wine')
        self.counter(13,13,6)
        for x in [13.38,18.62]:
            self.lamp(x,13.41,1.06)
        # Silver-domed chafing dishes and tiered tasting platters along the buffet.
        for i,x in enumerate((14.5,15.5,16.5,17.5)):
            self.disc('gold',x,1.08,13.48,.38)
            self.disc('white',x,1.10,13.48,.30)
            self.disc('pearl' if i%2==0 else 'red',x,1.13,13.48,.21)
            self.disc('honey' if i%2==0 else 'gold',x,1.16,13.48,.09)
        # Upholstered facing booths around white-linen dining tables.
        for x in (9,20):
            self.rug(x-.15,14.62,3.30,5.68,'wine')
            self.couch(x,15,3,'velvet',facing='south')
            self.dining_table(x,16,3,2)
            self.couch(x,19,3,'velvet',facing='north')
        for x,z in [(12,12),(19,12),(8,21),(23,21)]:
            self.palm(x,z)
        # A folded napkin shaped like the pilot's green sailboat, centered on a plate.
        self.disc('white',10.50,.825,17.44,.32)
        self.disc('gold',10.50,.82,17.44,.36)
        self.face('jade',[(10.22,.88,17.44),(10.34,1.02,17.44),(10.74,1.02,17.44),(10.62,.88,17.44)])
        self.face('mint',[(10.33,1.02,17.42),(10.55,1.38,17.42),(10.58,1.02,17.42),(10.42,1.02,17.42)])
        self.flat('rose',14.86,17.9,2.28,2.28,.071)

    def helm(self):
        self.counter(13,13,6)
        for x in (13.1,17.14):
            self.box('ink',x,1.06,13.09,1.72,.86,.26)
            self.front('radar',x+.08,1.15,13.38,1.56,.71)
            for i in range(6):
                self.box(('gold','red','teal')[i%3],x+.11+i*.25,1.06,13.62,.17,.1,.14)
        # The brass watch bell alongside the wheel.
        self.box('gold',15,1.06,13.25,.08,.72,.09)
        self.box('gold',14.82,1.31,13.25,.44,.12,.38,top='honey')
        self.box('gold',14.89,1.42,13.29,.3,.25,.30,top='honey')
        self.box('bronze',15.78,1.06,13.20,.44,1.11,.28,top='gold')
        # A brass ship's wheel with alternating rim highlights and eight handles.
        def spoke(i,r,w):
            a = i*math.pi/8
            return 16+r*math.cos(a)-w*math.sin(a),2+r*math.sin(a)+w*math.cos(a),13.71
        for i in range(16):
            if i%2==0:
                self.face('wood',[spoke(i,0,-.063),spoke(i,0,.063),spoke(i,1.12,.063),spoke(i,1.12,-.063)])
                self.face('gold',[spoke(i,.94,-.085),spoke(i,.94,.085),spoke(i,1.08,.085),spoke(i,1.08,-.085)])
            self.face('honey' if i%4==1 else 'gold',[spoke(i,.69,0),spoke(i,.86,0),spoke(i+1,.86,0),spoke(i+1,.69,0)])
        self.box('gold',15.83,1.83,13.69,.34,.34,.14)
        self.box('navy',15.91,1.91,13.85,.18,.18,.08)

    def captain_study(self):
        # Bespoke starboard bridge credenza (maritime logbooks + brass binnacle) and desk.
        self.counter(20,14,3,1)
        # Stacked leather maritime logbooks and brass chronometer cabinet.
        for i,c in enumerate(('velvet','indigo','jade','wine','teal','cherry','navy','bronze')):
            self.box(c,20.14+i*.19,1.07,14.12,.15,.44,.62,top='gold' if i%3==0 else 'ivory')
        # Brass compass binnacle pedestal on the east end of the credenza.
        self.box('bronze',22.02,1.06,14.18,.70,.24,.64,top='gold')
        self.disc('navy',22.37,1.32,14.50,.26)
        self.disc('aqua',22.37,1.34,14.50,.18)
        self.disc('honey',22.37,1.36,14.50,.06)
        # Captain's logbook writing table with open journal and warm desk lamp.
        self.block(20,16,3,1)
        self.shadow(20,16,3,.90)
        self.box('wood',20.16,.08,16.12,2.68,.64,.72,top='leather')
        self.box('gold',20.06,.72,16.06,2.88,.10,.84,top='wood')
        self.flat('jade',20.24,16.18,2.52,.60,.835)
        self.flat('ivory',21.02,16.26,.94,.46,.85)
        for i in range(3):
            self.flat('wood',21.10,16.34+i*.11,.34,.03,.86)
            self.flat('wood',21.54,16.34+i*.11,.34,.03,.86)
        self.lamp(20.46,16.46,.84)
        self.disc('gold',22.46,.85,16.48,.20)

    def wheelhouse(self):
        self.rug(12.57,12.7,6.86,6.85,'indigo')
        self.flat('rose',13.61,14.4,4.78,4.78,.08)
        self.helm()
        self.counter(9,14,3,2)
        self.flat('chart',9.14,14.08,2.7,1.82,1.088)
        self.lamp(9.35,15.65,1.10)
        self.captain_study()
        for x,z in [(12,12),(19,12),(23,12),(8,21),(23,21)]:
            self.palm(x,z)
        for x in (9,20):
            self.couch(x,19,3,'teal')
            self.tea(x,21,3)

    def furnish(self):
        (self.salon,self.dining,self.wheelhouse)[self.n-1]()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-files',action='store_true')
    args = parser.parse_args()
    tiles = art()
    tex, pal = [], []
    for k,im in tiles.items():
        if k=='rose':
            im=im.convert('RGBA')
            for j in range(im.height):
                for i in range(im.width):
                    if im.getpixel((i,j))[:3]==(255,0,255):
                        im.putpixel((i,j),(0,0,0,0))
        pixels = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
        img = SimpleNamespace(indices=None,width=im.width,height=im.height,
                              pixels=[pixels[i:i+im.width] for i in range(0,len(pixels),im.width)])
        t,p = nsbtx.encode_texture('my_'+k,img,'pltt16',c0=int(k=='rose'))
        tex.append(t)
        pal.append(p)
    atlas = nsbtx.build(tex,pal)
    assert len(atlas) < 160*1024
    files = {MODELS/'texture_sets/map_texture_set_086.nsbtx':atlas}
    for n in range(1,4):
        deck = Deck(n,tiles)
        deck.room()
        deck.furnish()
        files[MODELS/f'data/map_data_{686+n}.bin'] = deck.build()
    for p,data in files.items():
        if args.check_files:
            assert p.read_bytes()==data,p
        elif not p.exists() or p.read_bytes()!=data:
            p.write_bytes(data)


if __name__=='__main__':
    main()
