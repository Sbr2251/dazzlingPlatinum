"""Draws the land of vb_land.py as one organic surface instead of a stack of boxes.

Every tile keeps its height, so collision stays on the grid, but wherever the ground breaks (a cliff) or changes (trail, sand,
another grass) the shared border is rounded at its corners and wanders by a fraction of a tile. Both neighbours use the same
border, so the surface has no cracks. Cliffs bulge and lean out towards their foot, with their rock drawn at one scale and their
courses level right round a hill. Steps, bridge, paving and buildings keep straight, exact edges.
"""
from __future__ import annotations

import math
from collections import defaultdict

LOCKED = {"step", "deck"}
LOCKED_SURF = {"cobble", "tower"}
SOD = {"grass": "vb_sod", "mix": "vb_sod_mix", "aut": "vb_sod_aut", "road": "vb_road", "cobble": "vb_cobble", "sand": "vb_sand"}
LIP = {"grass": "vb_lip", "mix": "vb_lip_mix", "aut": "vb_lip_aut"}
FRINGE = {"grass": "vb_turf", "mix": "vb_turf_mix", "aut": "vb_turf_aut"}
RATE = {"road": .5, "cobble": .5, "sand": .5}
SEG = 2                      # straight pieces along one tile of border (even)
WANDER = .17                 # how far a border strays from the grid, in tiles


def _hash(i, j, k=0):
    n = (i * 374761393 + j * 668265263 + k * 2147483647) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 32767.5 - 1


def noise(x, y, k=0):
    i, j = math.floor(x), math.floor(y)
    u, v = x - i, y - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return (_hash(i, j, k) * (1 - u) + _hash(i + 1, j, k) * u) * (1 - v) + (_hash(i, j + 1, k) * (1 - u) + _hash(i + 1, j + 1, k) * u) * v


def noise3(x, y, z, k=0):
    j = math.floor(y)
    v = y - j
    v = v * v * (3 - 2 * v)
    return noise(x, z, k + 31 * j) * (1 - v) + noise(x, z, k + 31 * (j + 1)) * v


def wander(x, z):
    return (WANDER * (noise(x * .55, z * .55, 5) * .9 + noise(x * 1.35, z * 1.35, 9) * .5),
            WANDER * (noise(x * .55, z * .55, 17) * .9 + noise(x * 1.35, z * 1.35, 23) * .5))


def snap(v):
    """To a sixteenth of a tile: the model format stores such points in half the space."""
    return round(v * 16) / 16


class Surface:
    def __init__(self, land):
        self.L = land
        W, H = land.W, land.H
        self.locked = [[False] * W for _ in range(H)]
        for z in range(H):
            for x in range(W):
                self.locked[z][x] = land.kind[z][x] in LOCKED or land.surf[z][x] in LOCKED_SURF
        for x0, z0, x1, z1 in land.SQUARE:
            for z in range(z0, min(z1, H)):
                for x in range(x0, x1):
                    self.locked[z][x] = True
        self.edges = {}
        self.at = defaultdict(list)
        self._find_edges()
        self.curves = {k: self._curve(k) for k in self.edges}
        self.on_slope = {}                            # both sides of a border along the beach take the sand's height
        for e, (a, b, kind) in self.edges.items():
            sand = next((t for t in (a, b) if land.kind[t[1]][t[0]] == "slope"), None)
            if sand and kind == "seam":
                for p, q in self.curves[e]:
                    self.on_slope[p, q] = land.beach_height(q)
        self._corner_normals()

    # -- which borders matter -------------------------------------------------------------------------------------------------
    def cls(self, x, z):
        L = self.L
        s = L.surf[z][x]
        if L.kind[z][x] == "deck":
            return "water" if s in self.L.WATER else s
        if (x, z) in L.trail and s in self.L.GRASSY:
            return "road"
        return "water" if s in self.L.WATER else s

    def ground(self, x, z):
        return self.cls(x, z)

    def _find_edges(self):
        """edges[(x, z, 'h')] is the border between tile (x, z - 1) and (x, z); 'v' between (x - 1, z) and (x, z)."""
        L = self.L
        for z in range(self.L.H + 1):
            for x in range(self.L.W + 1):
                for o in "hv":
                    a, b = ((x, z - 1), (x, z)) if o == "h" else ((x - 1, z), (x, z))
                    if o == "h" and x >= self.L.W or o == "v" and z >= self.L.H:
                        continue
                    ina, inb = (0 <= t[0] < self.L.W and 0 <= t[1] < self.L.H for t in (a, b))
                    if not (ina and inb):
                        continue
                    da, db = ("s", "n") if o == "h" else ("e", "w")
                    ha, hb = L.raw_edge(*a, da), L.raw_edge(*b, db)
                    gap = max(abs(p - q) for p, q in zip(ha, hb))
                    ca, cb = self.cls(*a), self.cls(*b)
                    if gap < .02 and (ca == cb or "step" in (ca, cb)):
                        continue
                    if ca == cb == "water" and gap < .02:
                        continue
                    self.edges[x, z, o] = (a, b, "cliff" if gap >= .14 else "seam")
                    end = (x + 1, z) if o == "h" else (x, z + 1)
                    self.at[x, z].append((x, z, o))
                    self.at[end].append((x, z, o))

    def corner_locked(self, x, z):
        if x in (0, self.L.W) or z in (0, self.L.H):
            return True
        return any(0 <= a < self.L.W and 0 <= b < self.L.H and self.locked[b][a] for a, b in ((x - 1, z - 1), (x, z - 1), (x - 1, z), (x, z)))

    def _turn(self, c):
        """The two far ends of the borders meeting at a corner when they turn there, else None."""
        es = self.at[c]
        if len(es) != 2 or es[0][2] == es[1][2] or self.corner_locked(*c):
            return None
        return es

    @staticmethod
    def _mid(e):
        return (e[0] + .5, e[1]) if e[2] == "h" else (e[0], e[1] + .5)

    def _curve(self, e):
        """SEG + 1 points along a border, from its low end to its high end."""
        x, z, o = e
        ends = [(x, z), (x + 1, z) if o == "h" else (x, z + 1)]
        m = self._mid(e)
        pts = []
        for i in range(SEG + 1):
            t = i / SEG
            c = ends[0] if t <= .5 else ends[1]
            k = abs(t - .5) * 2                       # 0 in the middle of the border, 1 at the corner
            turn = self._turn(c)
            if turn:
                other = self._mid(turn[0] if turn[1] == e else turn[1])
                s = 1 - k * .5                        # Bezier from the other border's middle, through the corner, to ours
                px = (1 - s) ** 2 * other[0] + 2 * s * (1 - s) * c[0] + s * s * m[0]
                pz = (1 - s) ** 2 * other[1] + 2 * s * (1 - s) * c[1] + s * s * m[1]
            else:
                px, pz = m[0] + (c[0] - m[0]) * k, m[1] + (c[1] - m[1]) * k
            amp = 1.0
            for q, j in ((ends[0], t), (ends[1], 1 - t)):
                if self.corner_locked(*q):
                    amp = min(amp, j * 1.6)
            if self.edges[e][2] == "seam":
                amp *= 1 + 1.8 * (1 - k)              # soft ground wanders more than rock
            if any(self.L.surf[q[1]][q[0]] in self.L.WATER and self.L.level(*q) > self.L.RIVER + 1 for q in self.edges[e][:2]):
                amp *= 1 - .75 * (1 - k)              # a brink water pours over stays nearly straight
            both = self.corner_locked(*ends[0]) and self.corner_locked(*ends[1])
            if both:
                amp = 0.0
            dx, dz = wander(px, pz)
            pts.append((snap(px + dx * amp), snap(pz + dz * amp)))
        return pts

    def corner(self, x, z):
        for e in self.at.get((x, z), ()):
            c = self.curves[e]
            return c[0] if (e[0], e[1]) == (x, z) else c[-1]
        return (x, z)

    # -- cliffs ---------------------------------------------------------------------------------------------------------------
    def _side(self, e):
        """+1 if the second tile (south or east of the border) is the low side."""
        a, b, _ = self.edges[e]
        return 1 if self.L.raw_edge(*a, "s" if e[2] == "h" else "e")[0] + self.L.raw_edge(*a, "s" if e[2] == "h" else "e")[1] >= \
            sum(self.L.raw_edge(*b, "n" if e[2] == "h" else "w")) else -1

    def _normals(self, e):
        c, s = self.curves[e], self._side(e)
        out = []
        for i in range(SEG + 1):
            p, q = c[max(0, i - 1)], c[min(SEG, i + 1)]
            tx, tz = q[0] - p[0], q[1] - p[1]
            ln = math.hypot(tx, tz) or 1
            n = (-tz / ln * s, tx / ln * s) if e[2] == "h" else (tz / ln * s, -tx / ln * s)
            out.append(n)
        return out

    def _corner_normals(self):
        self.normal = {e: self._normals(e) for e, v in self.edges.items() if v[2] == "cliff"}
        self.facing = {e: list(n) for e, n in self.normal.items()}
        self.lean, self.drop = {}, {}
        for e in self.normal:
            a, b, _ = self.edges[e]
            up, low = (a, b) if self._side(e) > 0 else (b, a)
            ds = ("s", "n") if e[2] == "h" else ("e", "w")
            ds = ds if up == a else ds[::-1]
            d = max(p - q for p, q in zip(self.L.raw_edge(*up, ds[0]), self.L.raw_edge(*low, ds[1])))
            lim = .16 if low in self.L.trail or self.locked[low[1]][low[0]] else .36
            sheer = self.L.surf[up[1]][up[0]] in self.L.WATER    # rock behind a waterfall stays behind it
            self.drop[e] = 0 if sheer else d
            self.lean[e] = 0 if sheer else min(lim, .05 + .075 * d)
        self.fixed = set()                            # corners where three cliffs meet: every face stays on the line there
        for c, es in self.at.items():
            es = [e for e in es if e in self.normal]
            if not es:
                continue
            ns = [self.normal[e][0 if (e[0], e[1]) == c else -1] for e in es]
            sx, sz = sum(n[0] for n in ns), sum(n[1] for n in ns)
            ln = math.hypot(sx, sz)
            n = (sx / ln, sz / ln) if ln > .3 else ns[0]
            for e in es:
                self.normal[e][0 if (e[0], e[1]) == c else -1] = n
            if len(es) != 2 or ln <= .3:
                self.fixed.add(c)
        # Corners where no cliff may spread: junctions, the map's rim, and beside steps or paving. Every cliff at such a
        # corner has to agree, or a crack opens between them.
        self.pinned = set(self.fixed)
        for e in self.normal:
            a, b, _ = self.edges[e]
            low = b if self._side(e) > 0 else a
            x, z, o = e
            for c in ((x, z), (x + 1, z) if o == "h" else (x, z + 1)):
                if self.locked[low[1]][low[0]] or c[0] in (0, self.L.W) or c[1] in (0, self.L.H):
                    self.pinned.add(c)

        # Cliffs that join edge to edge are cut into the same number of courses, or a crack opens where they bulge.
        self.courses = {}
        for e in self.normal:
            if e in self.courses:
                continue
            run, todo = {e}, [e]
            while todo:
                x, z, o = todo.pop()
                for c in ((x, z), (x + 1, z) if o == "h" else (x, z + 1)):
                    if c not in self.pinned:
                        new = [q for q in self.at[c] if q in self.normal and q not in run]
                        run.update(new)
                        todo += new
            k = max(1, min(8, math.ceil(max(self._drop(q) for q in run))))
            self.courses.update(dict.fromkeys(run, k))

    def _drop(self, e):
        a, b, _ = self.edges[e]
        ds = ("s", "n") if e[2] == "h" else ("e", "w")
        return max(abs(p - q) for p, q in zip(self.L.raw_edge(*a, ds[0]), self.L.raw_edge(*b, ds[1])))

    def _shared(self, table, e, i):
        """A value along a cliff that agrees with the next cliff where they meet."""
        x, z, o = e
        c = (x, z) if i == 0 else ((x + 1, z) if o == "h" else (x, z + 1)) if i == SEG else None
        return min(table[q] for q in self.at[c] if q in table) if c else table[e]

    def foot(self, e, i):
        """How far a cliff leans out at its foot."""
        return self._shared(self.lean, e, i) * self._env(e, i)

    def _env(self, e, i):
        x, z, o = e
        ends = [(x, z), (x + 1, z) if o == "h" else (x, z + 1)]
        t = i / SEG
        k = 1.0
        for c, j in ((ends[0], t), (ends[1], 1 - t)):
            if c in self.pinned:
                k = min(k, j * 2)
        return k

    # -- drawing --------------------------------------------------------------------------------------------------------------
    def tile_ring(self, x, z):
        """The border of a tile as [(px, pz)], clockwise seen from above, and whether it's still a plain square."""
        ring, plain = [], True
        for (e, rev) in (((x, z, "h"), False), ((x + 1, z, "v"), False), ((x, z + 1, "h"), True), ((x, z, "v"), True)):
            if e in self.curves:
                c = self.curves[e][::-1] if rev else self.curves[e]
                ring += c[:-1]
                plain = False
            else:
                p = (e[0], e[1]) if not rev else ((e[0] + 1, e[1]) if e[2] == "h" else (e[0], e[1] + 1))
                q = self.corner(*p)
                ring.append(q)
                plain = plain and q == p
        return ring, plain

    def height(self, x, z, px, pz):
        nw, ne, sw, se = self.L.h[z][x]
        if nw == ne == sw == se:
            return nw
        u, v = px - x, pz - z
        return (nw + (ne - nw) * u) * (1 - v) + (sw + (se - sw) * u) * v

    def draw(self, m, cx0, cz0=0):
        """One chunk's share, in x from its west edge and z from the top of the whole map."""
        self.rows = range(cz0, min(cz0 + 32, self.L.H))
        self._ground(m, cx0)
        self._water(m, cx0)
        for e, (a, b, kind) in sorted(self.edges.items()):
            if (cx0 <= a[0] < cx0 + 32 if e[2] == "h" else cx0 <= e[0] < cx0 + 32) and (a[1] if e[2] == "h" else e[1]) in self.rows:
                if kind == "cliff":
                    self._cliff(m, cx0, e)
                self._seam(m, cx0, e)

    def _ground(self, m, cx0):
        L, done = self.L, set()
        for z in self.rows:
            for x in range(cx0, cx0 + 32):
                g = self.ground(x, z)
                if g in ("water", "step", "tower") or L.kind[z][x] == "deck":
                    continue
                mat, r = SOD[g], RATE.get(g, .25)
                ring, plain = self.tile_ring(x, z)
                pts = [((p - cx0), self.on_slope.get((p, q), self.height(x, z, p, q)), q) for p, q in ring]
                if L.kind[z][x] == "bank":                    # its corners keep their own height even where the shore moved them
                    at = {self.corner(x + i, z + j): L.h[z][x][i + 2 * j] for i in (0, 1) for j in (0, 1)}
                    pts = [(p[0], self.on_slope.get(q, at.get(q, p[1])), p[2]) for p, q in zip(pts, ring)]
                uv = [(p * r, q * r) for p, _, q in pts]
                if plain:
                    if (x, z) in done:
                        continue
                    n = 1
                    while x + n < cx0 + 32 and L.h[z][x + n] == L.h[z][x] and len(set(L.h[z][x])) == 1 and self.ground(x + n, z) == g and L.kind[z][x + n] == "flat" and self.tile_ring(x + n, z)[1]:
                        done.add((x + n, z))
                        n += 1
                    pts[1], pts[2] = (pts[1][0] + n - 1, *pts[1][1:]), (pts[2][0] + n - 1, *pts[2][1:])
                    uv = [(p * r, q * r) for p, _, q in pts]
                    a, b, c, d = pts                                        # nw ne se sw
                    m.quad(mat, a, d, c, b, [uv[0], uv[3], uv[2], uv[1]])
                else:
                    cx, cz = sum(p[0] for p in pts) / len(pts), sum(p[2] for p in pts) / len(pts)
                    c = (cx, self.height(x, z, cx + cx0, cz), cz)
                    keep = [i for i in range(len(pts)) if math.dist(pts[i], pts[i - 1]) > 1e-4]
                    pts, uv, cu = [pts[i] for i in keep], [uv[i] for i in keep], (cx * r, cz * r)
                    n = len(pts)
                    if len({round(p[1], 4) for p in pts}) > 1:   # sloped: a quad could be split across its fold and crack
                        for i in range(n):
                            m.tri(mat, c, pts[(i + 1) % n], pts[i], [cu, uv[(i + 1) % n], uv[i]])
                        continue
                    for i in range(0, n - 1, 2):
                        m.quad(mat, c, pts[(i + 2) % n], pts[i + 1], pts[i], [cu, uv[(i + 2) % n], uv[i + 1], uv[i]])
                    if n % 2:
                        m.tri(mat, c, pts[0], pts[n - 1], [cu, uv[0], uv[n - 1]])

    def _water(self, m, cx0):
        """One sheet per tile, spread under the shore so nothing shows through at the edge."""
        L = self.L
        for z in self.rows:
            for x in range(cx0, cx0 + 32):
                near = [(a, b) for a in (x - 1, x, x + 1) for b in (z - 1, z, z + 1) if 0 <= a < self.L.W and 0 <= b < self.L.H and L.surf[b][a] in self.L.WATER]
                deep = {L.h[b][a][0] for a, b in near if L.surf[b][a] == "void"}
                for h in sorted({L.h[b][a][0] for a, b in near}):
                    own = L.surf[z][x] in self.L.WATER
                    if own and h != L.h[z][x][0] or not own and min(L.h[z][x]) <= h:
                        continue
                    lx = x - cx0
                    x0, x1 = (-14.0 if x == 0 else lx), lx + (9.0 if x == self.L.W - 1 else 1.0)
                    m.quad("vb_void" if h in deep else "vb_stream", (x0, h, z), (x0, h, z + 1), (x1, h, z + 1), (x1, h, z),
                           [(x0 * .25, z * .25), (x0 * .25, z * .25 + .25), (x1 * .25, z * .25 + .25), (x1 * .25, z * .25)])
                if z == self.L.H - 1 and L.surf[z][x] == "sea":
                    lx = x - cx0
                    x0 = -14.0 if x == 0 else lx
                    m.quad("vb_stream", (x0, self.L.SEA, self.L.H), (x0, -1.2, self.L.H), (lx + 1, -1.2, self.L.H), (lx + 1, self.L.SEA, self.L.H), [(0, 0), (0, .45), (.25, .45), (.25, 0)])

    def _cliff(self, m, cx0, e):
        L = self.L
        a, b, _ = self.edges[e]
        s = self._side(e)
        up, low = (a, b) if s > 0 else (b, a)
        ds = ("s", "n") if e[2] == "h" else ("e", "w")
        du, dl = ds if s > 0 else ds[::-1]
        ht, hb = L.raw_edge(*up, du), L.raw_edge(*low, dl)
        pts, ns = self.curves[e], self.normal[e]
        drop = max(t - q for t, q in zip(ht, hb))
        K = self.courses[e]
        u0 = (e[0] + 3 * e[1]) % 4
        rows = []
        for j in range(K + 1):
            f = j / K
            row = []
            for i in range(SEG + 1):
                t = i / SEG
                top, bot = ht[0] + (ht[1] - ht[0]) * t, hb[0] + (hb[1] - hb[0]) * t
                bot = min(top, bot)
                y = top + (bot - .10 - top) * f
                (px, pz), (nx, nz) = pts[i], ns[i]
                env = self._env(e, i)
                tall = self._shared(self.drop, e, i)
                bulge = min(.20, .066 * tall) * math.sin(math.pi * min(1, f * 1.15)) if tall > 1.0 else 0
                if tall > 2.2 and j >= K - 1:
                    bulge += .07                          # heavier stones at the foot stand proud of the wall
                out = self.foot(e, i) * f ** 1.2 + env * bulge * (.55 + .75 * noise3(px * 1.5, y * .9, pz * 1.5, 3))
                u = (u0 + t if e[2] == "h" else u0 - t) * .25
                row.append(((snap(px + nx * out) - cx0, y if j in (0, K) else snap(y), snap(pz + nz * out)), (u, -y * .5)))
            rows.append(row)
        for r0, r1 in zip(rows, rows[1:]):
            for i in range(SEG):
                q = (r0[i], r1[i], r1[i + 1], r0[i + 1])
                if self.facing[e][i][1] < -.93 and self.facing[e][i + 1][1] < -.93:
                    continue                                  # faces away from the camera, which looks north
                if abs(q[0][0][1] - q[1][0][1]) + abs(q[3][0][1] - q[2][0][1]) < .02:
                    continue
                if (e[2] == "h") != (s > 0):
                    q = q[::-1]
                m.rock("vb_rock_s" if drop > 2.6 and r0 is rows[(K + 1) // 2 - 1] and K > 2 else "vb_rock_b" if drop > 2.2 and (r1 is rows[-1] or noise(pts[i][0] * .45, pts[i][1] * .45 + r0[0][0][1] * .5, 33) > .38) else "vb_rock", [p for p, _ in q], [t for _, t in q], out=self.facing[e][i])
        self._lip(m, cx0, e, up, ht, hb)
        self._base(m, cx0, e, low, hb, drop)

    def _strip(self, m, mat, cx0, rows, e, flip_v=False):
        """rows: [(points, v)] running along a border; faces up or out."""
        u0 = (e[0] + 3 * e[1]) % 4
        for (r0, v0), (r1, v1) in zip(rows, rows[1:]):
            for i in range(SEG):
                u = [(u0 + k / SEG if e[2] == "h" else u0 - k / SEG) * .25 for k in (i, i + 1)]
                q = [(snap(p[0]), p[1], snap(p[2])) for p in (r0[i], r1[i], r1[i + 1], r0[i + 1])]
                t = [(u[0], v0), (u[0], v1), (u[1], v1), (u[1], v0)]
                m.up(mat, [(p[0] - cx0, p[1], p[2]) for p in q], t)

    def _lip(self, m, cx0, e, up, ht, hb):
        """Turf rolling over the edge, with a ragged bright fringe."""
        g = self.ground(*up)
        inner = .17
        if g == "step" and len(set(self.L.h[up[1]][up[0]][:2])) == 2 and e[2] == "h":      # grass creeps in over the edge of an earth ramp
            g, inner = self.L.ramp_turf(up[0]), .30 + .09 * noise(e[0] * 1.3, e[1], 71)
        elif g == "step":
            return
        elif g == "road" and "step" not in (self.L.kind[t[1]][t[0]] for t in self.edges[e][:2]):      # a worn trail still has turf along its cliff edge
            g, inner = {"grass": "grass", "mix": "mix", "aut": "aut"}[self.L.surf[up[1]][up[0]]], .34 + .10 * noise(e[0] * 1.3, e[1], 71)
        if g not in LIP:
            return
        pts, ns = self.curves[e], self.normal[e]
        a, b, c = [], [], []
        for i in range(SEG + 1):
            t = i / SEG
            top, bot = ht[0] + (ht[1] - ht[0]) * t, hb[0] + (hb[1] - hb[0]) * t
            (px, pz), (nx, nz) = pts[i], ns[i]
            hang = min(.42, max(.0, top - bot) * .55)
            k = .25 + .75 * self._env(e, i)
            a.append((px - nx * inner, top + .03, pz - nz * inner))
            b.append((px + nx * .07 * k, top + .015, pz + nz * .07 * k))
            c.append((px + nx * .15 * k, top - hang, pz + nz * .15 * k))
        self._strip(m, LIP[g], cx0, [(a, .02), (b, .42), (c, .98)], e)

    def _base(self, m, cx0, e, low, hb, drop):
        """Shade where a cliff meets the ground, foam where it meets water."""
        pts, ns = self.curves[e], self.normal[e]
        g = self.ground(*low)
        if g in ("step", "tower") or self.L.surf[low[1]][low[0]] == "void":
            return
        water = g == "water"
        wide = .62 if water else min(.62, .2 + .13 * drop)
        a, b = [], []
        for i in range(SEG + 1):
            y = hb[0] + (hb[1] - hb[0]) * i / SEG + (.03 if water else .02)
            (px, pz), (nx, nz) = pts[i], ns[i]
            f = self.foot(e, i)
            a.append((px + nx * (f - .04), y, pz + nz * (f - .04)))
            b.append((px + nx * (f + wide), y, pz + nz * (f + wide)))
        if water:
            self._strip(m, "vb_surf", cx0, [(a, .02), (b, .98)], e)
        else:
            u0 = [(.5, .95), (.5, .52), (.5, .52), (.5, .95)]
            for i in range(SEG):
                m.up("vb_shade", [(snap(p[0]) - cx0, p[1], snap(p[2])) for p in (a[i], b[i], b[i + 1], a[i + 1])], u0)

    def _seam(self, m, cx0, e):
        """Where level ground changes: grass creeps over trail, sand and paving, and one grass feathers into the next."""
        a, b, kind = self.edges[e]
        ga, gb = self.ground(*a), self.ground(*b)
        rank = {"grass": 4, "mix": 3, "aut": 2, "sand": 1, "road": 0, "cobble": 0, "water": -1}
        L = self.L
        ds = ("s", "n") if e[2] == "h" else ("e", "w")
        ha, hb = L.raw_edge(*a, ds[0]), L.raw_edge(*b, ds[1])
        if max(abs(p - q) for p, q in zip(ha, hb)) > .14 or ga == gb or "step" in (ga, gb) or "tower" in (ga, gb):
            return
        if "deck" in (L.kind[a[1]][a[0]], L.kind[b[1]][b[0]]):
            return
        hi, lo, s = (a, b, 1) if rank[ga] > rank[gb] else (b, a, -1)
        g, w = self.ground(*hi), self.ground(*lo)
        pts = self.curves[e]
        ns = []
        for i in range(SEG + 1):
            p, q = pts[max(0, i - 1)], pts[min(SEG, i + 1)]
            tx, tz = q[0] - p[0], q[1] - p[1]
            ln = math.hypot(tx, tz) or 1
            ns.append((-tz / ln * s, tx / ln * s) if e[2] == "h" else (tz / ln * s, -tx / ln * s))
        for idx, c in ((0, (e[0], e[1])), (-1, (e[0] + 1, e[1]) if e[2] == "h" else (e[0], e[1] + 1))):
            turn = self._turn(c)
            if turn:
                o = turn[0] if turn[1] == e else turn[1]
                p, q = self._mid(e), self._mid(o)
                d = (c[0] * 2 - p[0] - q[0], c[1] * 2 - p[1] - q[1])
                ln = math.hypot(*d) or 1
                n = (d[0] / ln, d[1] / ln)
                k = 1 if n[0] * ns[idx][0] + n[1] * ns[idx][1] > 0 else -1
                ns[idx] = (n[0] * k, n[1] * k)
        lo_h = L.raw_edge(*lo, (ds[1] if s > 0 else ds[0]))
        rows = []
        if w == "water":
            for d in (-.06, .62):
                rows.append([(p[0] + n[0] * d, self.L.SEA + .035 if d > 0 else lo_h[0] + .14, p[1] + n[1] * d) for p, n in zip(pts, ns)])
            self._strip(m, "vb_surf", cx0, [(rows[0], .02), (rows[1], .98)], e)
            return
        if g not in FRINGE:
            return
        for d in (-.05, .30):
            rows.append([(p[0] + n[0] * d, lo_h[0] + (lo_h[1] - lo_h[0]) * i / SEG + .022, p[1] + n[1] * d) for i, (p, n) in enumerate(zip(pts, ns))])
        self._strip(m, FRINGE[g], cx0, [(rows[0], .04), (rows[1], .92)], e)
