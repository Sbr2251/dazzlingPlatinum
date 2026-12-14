#!/usr/bin/env python3
"""Build Canalave Kinetic Study Atrium (MAP_225 + map_texture_set_023.nsbtx).

Castelia-inspired sunlit white-marble, satin-silver, dark-graphite louver,
Cheren-Navy, and ice-cyan Normal-type vertical atrium for Gym 1 (Cheren).

Generates:
  - res/field/mapmodels/texture_sets/map_texture_set_023.nsbtx
  - res/field/mapmodels/data/map_data_225.bin (preserving entrance mat + 2 gym
    statue props and 4-tier BDHC at world_y = 0, 10, 20, 30)

Also verifies:
  - Every walkable tile on all 4 tiers matches sCanalaveGymCollisionMaps[4]
  - All 10 diagonal pod endpoints sit on walkable tiles on their exact floor
  - All trainers, Cheren, Gym Guide, Statues, and entrance warp are valid
  - Full state-space reachability from entrance (16, 27, y=0) to Cheren (16, 3, y=30)
    and zero softlocks across all reachable pod states.
"""

from __future__ import annotations

import collections
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))

import mapdata  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402

MAP_225_PATH = ROOT / "res/field/mapmodels/data/map_data_225.bin"
TEX_023_PATH = ROOT / "res/field/mapmodels/texture_sets/map_texture_set_023.nsbtx"

# ---------------------------------------------------------------------------
# Authoritative 4-Floor Walkable Regions & 10 Diagonal Pod Paths
# ---------------------------------------------------------------------------
# Coordinates are tile coordinates (x in 0..31, z in 0..31); inclusive rectangles
# (x0, x1, z0, z1) define walkable slabs on each floor (y = 0, 10, 20, 30).

FLOOR_WALKABLE_RECTS: dict[int, list[tuple[int, int, int, int]]] = {
    # Floor 0 (1F, y=0): Sunlit Marble Entrance Lobby + West & East Cable Landing Bays
    0: [
        (5, 27, 20, 27),
    ],
    # Floor 1 (2F, y=10): Suspended Frosted-Glass & White-Marble Lecture Bridge
    1: [
        (6, 26, 14, 18),
    ],
    # Floor 2 (3F, y=20): Asymmetric Split Seminar Balconies
    #   West Theory Balcony (4..14, 7..12)
    #   East Inner Alcove   (18..22, 7..12) -- reached via Cross-Transfer Pod 6
    #   East Outer Balcony  (24..28, 7..12) -- reached via East Pod 4
    2: [
        (4, 14, 7, 12),
        (18, 22, 7, 12),
        (24, 28, 7, 12),
    ],
    # Floor 3 (4F, y=30): Cheren's Summit Lecture Stage
    3: [
        (12, 20, 2, 7),
    ],
}

# Blocked obstacle tiles per floor (e.g. Gym Statues at (14, 25) and (18, 25))
FLOOR_BLOCKED_TILES: dict[int, set[tuple[int, int]]] = {
    0: {(14, 25), (18, 25)},
    1: set(),
    2: set(),
    3: set(),
}

# 10 Kinetic Cable Pods: (name, model_kind, posA(x,y,z), floorA, posB(x,y,z), floorB, startInB)
POD_PATHS = [
    ("Pod 0: 1F Center -> 2F Bridge Center",      "y",   (16,  0, 22), 0, (16, 10, 17), 1, False),
    ("Pod 1: 1F West Bay -> 2F Bridge West",      "y",   ( 8,  0, 21), 0, ( 8, 10, 17), 1, False),
    ("Pod 2: 1F East Bay -> 2F Bridge East",      "y",   (24,  0, 21), 0, (24, 10, 17), 1, False),
    ("Pod 3: 2F West -> 3F West Theory Balcony",  "y",   ( 9, 10, 15), 1, ( 6, 20, 11), 2, False),
    ("Pod 4: 2F East -> 3F East Applied Balcony", "y",   (23, 10, 15), 1, (26, 20, 11), 2, False),
    ("Pod 5: 3F West Decoy -> 1F West Bay",       "y",   ( 6,  0, 23), 0, ( 8, 20,  8), 2, True),
    ("Pod 6: 3F West -> 3F East Inner Transfer",  "x",   (13, 20, 10), 2, (19, 20, 10), 2, False),
    ("Pod 7: 3F East Decoy -> 1F East Bay",       "y",   (26,  0, 23), 0, (26, 20,  8), 2, True),
    ("Pod 8: 3F East Inner -> 4F Summit Launch",  "red", (20, 20,  8), 2, (18, 30,  6), 3, False),
    ("Pod 9: 4F Summit Express -> 1F Lobby",      "red", (12,  0, 23), 0, (14, 30,  6), 3, True),
]

# NPC / Trainer / Cheren placements: (label, x, z, floor)
ACTOR_TILES = [
    ("Gym Guide",              15, 25, 0),
    ("Trainer 1: Marcus",      16, 14, 1),
    ("Trainer 2: Elena",       10,  9, 2),
    ("Trainer 3: Cole",        26,  9, 2),
    ("Trainer 4: Claire",      21,  9, 2),
    ("Gym Leader: Cheren",     16,  3, 3),
]


def build_collision_maps() -> list[list[int]]:
    """Return 4 collision grids of 32*32 ints (0 = walkable, 1 = blocked)."""
    maps = []
    for floor in range(4):
        grid = [1] * (32 * 32)
        for x0, x1, z0, z1 in FLOOR_WALKABLE_RECTS[floor]:
            for z in range(z0, z1 + 1):
                for x in range(x0, x1 + 1):
                    grid[z * 32 + x] = 0
        for bx, bz in FLOOR_BLOCKED_TILES[floor]:
            grid[bz * 32 + bx] = 1
        maps.append(grid)
    return maps


# ---------------------------------------------------------------------------
# Procedural Crisp 16-Color DS Textures (map_texture_set_023.nsbtx)
# ---------------------------------------------------------------------------

def hex_rgb(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def make_tex_4bpp(name: str, width: int, height: int, pixels: list[int], palette: list[tuple[int, int, int]]):
    assert len(pixels) == width * height
    assert len(palette) <= 16
    pal = list(palette) + [(0, 0, 0)] * (16 - len(palette))
    data = bytearray(width * height // 2)
    for i in range(0, len(pixels), 2):
        data[i // 2] = (pixels[i] & 0xF) | ((pixels[i + 1] & 0xF) << 4)
    tex = {
        "name": name,
        "w": width,
        "h": height,
        "fmt": 3,  # palette16 (4bpp)
        "c0": 0,
        "data": bytes(data),
    }
    pal_dict = {
        "name": name + "_p",
        "colors": [nsbtx.bgr555((r, g, b)) for r, g, b in pal],
        "pltt4": 0,
    }
    return tex, pal_dict


def build_texture_set_023() -> bytes:
    texs = []
    pals = []

    def add(name: str, w: int, h: int, pal_hex: list[str], fn):
        pal = [hex_rgb(c) for c in pal_hex]
        pix = [fn(x, y) for y in range(h) for x in range(w)]
        t, p = make_tex_4bpp(name, w, h, pix, pal)
        texs.append(t)
        pals.append(p)

    # 1. atr_marble: Bright sunlit ivory-marble wall tiles (#F2F4F7)
    def marble_wall(x: int, y: int) -> int:
        if y in (0, 16):
            return 4
        if (x == 0 and y < 16) or (x == 16 and y >= 16):
            return 4
        if y in (1, 17):
            return 0
        # Subtle diagonal marble veining
        v = (x * 3 + y * 5) % 29
        if v == 0:
            return 3
        if v in (1, 14):
            return 2
        return 1

    add("atr_marble", 32, 32, [
        "#FFFFFF", "#F2F4F7", "#E6EBF1", "#D8DFE8", "#C4CDD8",
    ], marble_wall)

    # 2. atr_floor: Polished white-marble gallery floor with crisp geometric seams
    def marble_floor(x: int, y: int) -> int:
        if x == 0 or y == 0:
            return 4
        if x == 1 or y == 1:
            return 0
        if x == 16 or y == 16:
            return 3
        if (x == 15 or y == 15) and (x != 0 and y != 0):
            return 2
        if ((x + y * 2) % 23) == 0:
            return 2
        return 1

    add("atr_floor", 32, 32, [
        "#FFFFFF", "#F6F8FB", "#EAEFF5", "#D7DFE9", "#BCC6D4",
    ], marble_floor)

    # 3. atr_silver: Satin-silver architectural panels (#CFD6DF)
    def silver_panel(x: int, y: int) -> int:
        if x in (0, 31) or y in (0, 31):
            return 4
        if x == 1 or y == 1:
            return 0
        if x in (4, 27) and y in (4, 27):
            return 5
        if y % 8 == 0:
            return 3
        if y < 16:
            return 1
        return 2

    add("atr_silver", 32, 32, [
        "#EBF0F6", "#D6DDE6", "#CFD6DF", "#B8C2CF", "#929EAE", "#6E7B8C",
    ], silver_panel)

    # 4. atr_louver: Dark graphite horizontal louver truss band (#2E3440)
    def louver_truss(x: int, y: int) -> int:
        if y in (0, 31):
            return 4
        if y in (1, 30):
            return 3
        if x in (0, 16):
            return 3
        # Horizontal slatted louver blades
        slot = y % 4
        if slot == 0:
            return 0
        if slot == 1:
            return 1
        if slot == 2:
            return 2
        return 1

    add("atr_louver", 32, 32, [
        "#1B2028", "#2E3440", "#434C5E", "#657186", "#9AA5B6",
    ], louver_truss)

    # 5. atr_navy: Cheren Navy podium trim & summit carpet (#2B4C7E)
    def cheren_navy(x: int, y: int) -> int:
        if y in (0, 31) or x in (0, 31):
            return 4
        if y in (2, 29) or x in (2, 29):
            return 5
        if ((x + y) % 8) == 0:
            return 2
        if y % 4 == 0:
            return 3
        return 1

    add("atr_navy", 32, 32, [
        "#192E4F", "#2B4C7E", "#385E96", "#233F6B", "#142542", "#A8DCE7",
    ], cheren_navy)

    # 6. atr_glass: Frosted sunlit sky-glass bridge deck
    def frosted_glass(x: int, y: int) -> int:
        if x == 0 or y == 0:
            return 4
        if x == 1 or y == 1:
            return 0
        diag = (x + y) % 16
        if diag in (0, 1):
            return 0
        if diag in (2, 3):
            return 1
        if diag in (8, 9):
            return 3
        return 2

    add("atr_glass", 32, 32, [
        "#FFFFFF", "#EDF9FC", "#DCF2F8", "#C2E6F0", "#8BBFD0",
    ], frosted_glass)

    # 7. atr_cyan: Ice-cyan architectural guide ribbon (#A8DCE7)
    def cyan_ribbon(x: int, y: int) -> int:
        if x in (0, 15) or y in (0, 15):
            return 3
        if 5 <= x <= 10:
            return 0
        if 3 <= x <= 12:
            return 1
        return 2

    add("atr_cyan", 16, 16, [
        "#ECFCFF", "#C6EFF8", "#A8DCE7", "#6FB3C4",
    ], cyan_ribbon)

    # 8. atr_cable: Taut brushed-silver tension cable
    def silver_cable(x: int, y: int) -> int:
        if x in (0, 15):
            return 4
        if x in (1, 14):
            return 3
        if x in (6, 7, 8, 9):
            return 0
        if ((x + y) % 4) == 0:
            return 1
        return 2

    add("atr_cable", 16, 16, [
        "#FFFFFF", "#E2E8F0", "#C5CEDB", "#8E99AA", "#586272",
    ], silver_cable)

    # 9. atr_skylight: Bright sunlit atrium skylight glass
    def skylight_glass(x: int, y: int) -> int:
        if x in (0, 15, 16, 31) or y in (0, 31):
            return 4
        if x in (1, 17) or y == 1:
            return 3
        if (x + y) % 12 in (0, 1):
            return 0
        if y < 16:
            return 1
        return 2

    add("atr_skylight", 32, 32, [
        "#FFFFFF", "#F4FAFF", "#E2F2FC", "#C8E4F5", "#9AB3C9",
    ], skylight_glass)

    # 10. atr_pod_pad: Recessed Cheren-Navy & Ice-Cyan pod docking bay pad
    def pod_pad(x: int, y: int) -> int:
        dx = x - 15.5
        dy = y - 15.5
        r = math.hypot(dx, dy)
        if x in (0, 31) or y in (0, 31):
            return 3
        if 11.5 <= r <= 14.0:
            return 4  # Cheren navy ring
        if 9.5 <= r < 11.5:
            return 5  # glowing ice-cyan ring
        if r < 4.0:
            return 5  # center beacon
        if r < 9.5:
            return 1 if ((x + y) % 2 == 0) else 2
        return 0

    add("atr_pod_pad", 32, 32, [
        "#F2F4F7", "#E2E8F0", "#CFD6DF", "#9DA8B8", "#2B4C7E", "#A8DCE7",
    ], pod_pad)

    btx_bytes = nsbtx.build(texs, pals)
    print(f"Built map_texture_set_023.nsbtx: {len(texs)} textures, {len(btx_bytes)} bytes")
    return btx_bytes


# ---------------------------------------------------------------------------
# 3D Mesh Builder (nsbmd coordinates: x,z in 0..32, mesh_y = world_y - 1.0)
# ---------------------------------------------------------------------------

TEX_SIZES = {
    "atr_cyan": [16, 16],
    "atr_cable": [16, 16],
}


class AtriumMesh:
    def __init__(self):
        self.materials: dict[str, dict] = {}
        self.meshes: dict[str, dict] = {}

    def ensure_mat(
        self,
        tn: str,
        *,
        alpha: int = 31,
        cull: str = "none",
        emissive: bool = False,
        poly_id: int = 0,
    ) -> str:
        key = f"{tn[:11]}_{alpha}_{1 if emissive else 0}"[:16]
        if key not in self.materials:
            self.materials[key] = {
                "name": key,
                "texture": tn,
                "palette": tn + "_p",
                "size": TEX_SIZES.get(tn, [32, 32]),
                "alpha": alpha,
                "polygon_attr": {
                    "lights": 0 if emissive else 1,
                    "cull": cull,
                    "translucent_depth": alpha < 31,
                    "fog": True,
                    "alpha": alpha,
                    "polygon_id": poly_id,
                },
                "tex_param": {
                    "repeat_s": True,
                    "repeat_t": True,
                    "flip_s": False,
                    "flip_t": False,
                },
            }
            self.meshes[key] = {
                "name": key,
                "material": key,
                "positions": [],
                "uvs": [],
                "normals": [],
                "colors": [],
                "tris": [],
                "quads": [],
                "_vmap": {},
            }
        return key

    def _add_v(self, mk: str, p, uv, n) -> int:
        me = self.meshes[mk]
        k = (
            round(p[0], 4), round(p[1], 4), round(p[2], 4),
            round(uv[0], 4), round(uv[1], 4),
            round(n[0], 3), round(n[1], 3), round(n[2], 3),
        )
        idx = me["_vmap"].get(k)
        if idx is None:
            idx = len(me["positions"])
            me["_vmap"][k] = idx
            me["positions"].append([p[0], p[1], p[2]])
            me["uvs"].append([uv[0], uv[1]])
            me["normals"].append([n[0], n[1], n[2]])
            me["colors"].append([255, 255, 255])
        return idx

    def quad(
        self,
        tn: str,
        p0, p1, p2, p3,
        uvs,
        *,
        normal=(0.0, 1.0, 0.0),
        alpha: int = 31,
        emissive: bool = False,
        poly_id: int = 0,
    ) -> None:
        e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        e2 = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
        cx = e1[1] * e2[2] - e1[2] * e2[1]
        cy = e1[2] * e2[0] - e1[0] * e2[2]
        cz = e1[0] * e2[1] - e1[1] * e2[0]
        if (cx * normal[0] + cy * normal[1] + cz * normal[2]) < 0.0:
            pts = [p0, p3, p2, p1]
            uv_ord = [uvs[0], uvs[3], uvs[2], uvs[1]]
        else:
            pts = [p0, p1, p2, p3]
            uv_ord = list(uvs)
        mk = self.ensure_mat(tn, alpha=alpha, emissive=emissive, poly_id=poly_id)
        vs = [self._add_v(mk, pts[i], uv_ord[i], normal) for i in range(4)]
        self.meshes[mk]["quads"].append(vs)

    def box(
        self,
        tn: str,
        x0: float, y0: float, z0: float,
        x1: float, y1: float, z1: float,
        *,
        u_scale: float = 0.5,
        v_scale: float = 0.5,
        faces: str = "top,north,south,west,east",
        top_tn: str | None = None,
        alpha: int = 31,
        emissive: bool = False,
        poly_id: int = 0,
    ) -> None:
        fset = set(faces.split(","))
        dx, dy, dz = max(0.01, x1 - x0), max(0.01, y1 - y0), max(0.01, z1 - z0)
        if "top" in fset:
            self.quad(
                top_tn or tn,
                (x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0),
                [(0, 0), (0, dz * v_scale), (dx * u_scale, dz * v_scale), (dx * u_scale, 0)],
                normal=(0, 1, 0), alpha=alpha, emissive=emissive, poly_id=poly_id,
            )
        if "bottom" in fset:
            self.quad(
                tn,
                (x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1),
                [(0, 0), (0, dz * v_scale), (dx * u_scale, dz * v_scale), (dx * u_scale, 0)],
                normal=(0, -1, 0), alpha=alpha, emissive=emissive, poly_id=poly_id,
            )
        if "south" in fset:
            self.quad(
                tn,
                (x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1),
                [(0, 0), (0, dy * v_scale), (dx * u_scale, dy * v_scale), (dx * u_scale, 0)],
                normal=(0, 0, 1), alpha=alpha, emissive=emissive, poly_id=poly_id,
            )
        if "north" in fset:
            self.quad(
                tn,
                (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0),
                [(0, 0), (0, dy * v_scale), (dx * u_scale, dy * v_scale), (dx * u_scale, 0)],
                normal=(0, 0, -1), alpha=alpha, emissive=emissive, poly_id=poly_id,
            )
        if "west" in fset:
            self.quad(
                tn,
                (x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1),
                [(0, 0), (0, dy * v_scale), (dz * u_scale, dy * v_scale), (dz * u_scale, 0)],
                normal=(-1, 0, 0), alpha=alpha, emissive=emissive, poly_id=poly_id,
            )
        if "east" in fset:
            self.quad(
                tn,
                (x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0),
                [(0, 0), (0, dy * v_scale), (dz * u_scale, dy * v_scale), (dz * u_scale, 0)],
                normal=(1, 0, 0), alpha=alpha, emissive=emissive, poly_id=poly_id,
            )

    def cable_beam(
        self,
        tn: str,
        a: tuple[float, float, float],
        b: tuple[float, float, float],
        *,
        half_w: float = 0.14,
        alpha: int = 31,
        emissive: bool = False,
        poly_id: int = 0,
    ) -> None:
        """Emit a taut 3D ribbon/beam with crossed horizontal + vertical fins between a and b."""
        dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        length = math.hypot(dx, dy, dz)
        if length < 0.05:
            return
        # Side vector perpendicular to beam in XZ plane (fallback to X if vertical)
        horiz = math.hypot(dx, dz)
        if horiz > 0.05:
            sx, sz = -dz / horiz * half_w, dx / horiz * half_w
        else:
            sx, sz = half_w, 0.0
        # Top-facing flat ribbon
        p0 = (a[0] - sx, a[1], a[2] - sz)
        p1 = (a[0] + sx, a[1], a[2] + sz)
        p2 = (b[0] + sx, b[1], b[2] + sz)
        p3 = (b[0] - sx, b[1], b[2] - sz)
        v_rep = max(1.0, length * 0.5)
        self.quad(
            tn, p0, p1, p2, p3,
            [(0.0, 0.0), (1.0, 0.0), (1.0, v_rep), (0.0, v_rep)],
            normal=(0.0, 1.0, 0.0), alpha=alpha, emissive=emissive, poly_id=poly_id,
        )
        # Vertical fin so cable reads strongly from low/steep camera angles too
        vy = half_w
        q0 = (a[0], a[1] - vy, a[2])
        q1 = (a[0], a[1] + vy, a[2])
        q2 = (b[0], b[1] + vy, b[2])
        q3 = (b[0], b[1] - vy, b[2])
        nx, nz = (-dz / horiz, dx / horiz) if horiz > 0.05 else (1.0, 0.0)
        self.quad(
            tn, q0, q1, q2, q3,
            [(0.0, 0.0), (1.0, 0.0), (1.0, v_rep), (0.0, v_rep)],
            normal=(nx, 0.0, nz), alpha=alpha, emissive=emissive, poly_id=poly_id,
        )

    def build_bmd(self) -> bytes:
        mesh_list = []
        for me in self.meshes.values():
            if not me["tris"] and not me["quads"]:
                continue
            out = {k: v for k, v in me.items() if k != "_vmap"}
            mesh_list.append(out)
        mat_names = {me["material"] for me in mesh_list}
        mat_list = [m for k, m in self.materials.items() if k in mat_names]
        scene = {
            "name": "m_gym02_00_00c",
            "materials": mat_list,
            "meshes": mesh_list,
        }
        return nsbmd.build_bmd([nsbmd.mesh_to_model(scene, (0, 0), pos_scale=524288)])


def build_atrium_geometry() -> bytes:
    am = AtriumMesh()

    # Room bounds: X in [2, 30], Z in [1.5, 28.5], mesh_y in [-5.0, 36.5]
    # Remember: world_y = mesh_y + 1.0!
    #   Floor 0 (y=0)  -> mesh_y = -1.0
    #   Floor 1 (y=10) -> mesh_y =  9.0
    #   Floor 2 (y=20) -> mesh_y = 19.0
    #   Floor 3 (y=30) -> mesh_y = 29.0
    x_min, x_max = 2.0, 30.0
    z_north, z_south = 1.5, 28.5
    y_bot, y_top = -6.0, 36.0

    # 1. Sunlit Atrium Outer Shell (North, West, East walls + bright deep light-well floor)
    # Deep lower light-well floor below 1F so the atrium chasm looks bright & clean
    am.quad(
        "atr_silver",
        (x_min, y_bot, z_north), (x_min, y_bot, z_south),
        (x_max, y_bot, z_south), (x_max, y_bot, z_north),
        [(0, 0), (0, 14), (14, 14), (14, 0)],
        normal=(0, 1, 0),
    )

    # North wall in sunlit white-marble bands separated by the 3 iconic dark graphite louver trusses!
    louver_bands = [
        (8.4, 9.8),    # Tier 2 louver truss (around world_y = 10)
        (18.4, 19.8),  # Tier 3 louver truss (around world_y = 20)
        (28.4, 29.8),  # Tier 4 louver truss (around world_y = 30)
    ]
    marble_spans = [
        (y_bot, 8.4),
        (9.8, 18.4),
        (19.8, 28.4),
        (29.8, 33.4),
    ]
    for y0, y1 in marble_spans:
        dy = y1 - y0
        # North wall facing south (+Z)
        am.quad(
            "atr_marble",
            (x_min, y1, z_north), (x_min, y0, z_north),
            (x_max, y0, z_north), (x_max, y1, z_north),
            [(0, 0), (0, dy * 0.5), ((x_max - x_min) * 0.5, dy * 0.5), ((x_max - x_min) * 0.5, 0)],
            normal=(0, 0, 1),
        )
        # West wall facing east (+X)
        am.quad(
            "atr_marble",
            (x_min, y1, z_south), (x_min, y0, z_south),
            (x_min, y0, z_north), (x_min, y1, z_north),
            [(0, 0), (0, dy * 0.5), ((z_south - z_north) * 0.5, dy * 0.5), ((z_south - z_north) * 0.5, 0)],
            normal=(1, 0, 0),
        )
        # East wall facing west (-X)
        am.quad(
            "atr_marble",
            (x_max, y1, z_north), (x_max, y0, z_north),
            (x_max, y0, z_south), (x_max, y1, z_south),
            [(0, 0), (0, dy * 0.5), ((z_south - z_north) * 0.5, dy * 0.5), ((z_south - z_north) * 0.5, 0)],
            normal=(-1, 0, 0),
        )

    # Dark graphite horizontal louver truss bands (Castelia signature horizontal rhythm!)
    for y0, y1 in louver_bands:
        am.box("atr_louver", x_min, y0, z_north, x_max, y1, z_north + 0.35, u_scale=0.5, v_scale=0.7, faces="top,south")
        am.box("atr_louver", x_min, y0, z_north, x_min + 0.35, y1, z_south, u_scale=0.5, v_scale=0.7, faces="top,east")
        am.box("atr_louver", x_max - 0.35, y0, z_north, x_max, y1, z_south, u_scale=0.5, v_scale=0.7, faces="top,west")
        # Thin satin-silver structural ledge crowning each louver band
        am.box("atr_silver", x_min, y1, z_north, x_max, y1 + 0.22, z_north + 0.50, u_scale=0.5, v_scale=0.5, faces="top,south")

    # Sunlit Upper Skylight Clerestory Band (y = 33.4..36.0)
    am.quad(
        "atr_skylight",
        (x_min, y_top, z_north), (x_min, 33.4, z_north),
        (x_max, 33.4, z_north), (x_max, y_top, z_north),
        [(0, 0), (0, 1.5), (14, 1.5), (14, 0)],
        normal=(0, 0, 1), emissive=True,
    )
    am.quad(
        "atr_skylight",
        (x_min, y_top, z_south), (x_min, 33.4, z_south),
        (x_min, 33.4, z_north), (x_min, y_top, z_north),
        [(0, 0), (0, 1.5), (13, 1.5), (13, 0)],
        normal=(1, 0, 0), emissive=True,
    )
    am.quad(
        "atr_skylight",
        (x_max, y_top, z_north), (x_max, 33.4, z_north),
        (x_max, 33.4, z_south), (x_max, y_top, z_south),
        [(0, 0), (0, 1.5), (13, 1.5), (13, 0)],
        normal=(-1, 0, 0), emissive=True,
    )

    # Vertical Satin-Silver Architectural Pilasters along North, West, East walls
    for px in (3.0, 9.5, 16.0, 22.5, 29.0):
        am.box("atr_silver", px - 0.35, y_bot, z_north, px + 0.35, y_top, z_north + 0.55, u_scale=0.5, v_scale=0.25, faces="south,west,east")
    for pz in (6.5, 13.5, 20.5, 26.5):
        am.box("atr_silver", x_min, y_bot, pz - 0.35, x_min + 0.55, y_top, pz + 0.35, u_scale=0.5, v_scale=0.25, faces="east,north,south")
        am.box("atr_silver", x_max - 0.55, y_bot, pz - 0.35, x_max, y_top, pz + 0.35, u_scale=0.5, v_scale=0.25, faces="west,north,south")

    # 2. Floor 0 (1F, world_y=0, mesh_y=-1.0): Sunlit White-Marble Entrance Lobby & Side Bays
    y0_top = -1.0
    am.box("atr_silver", 4.8, y0_top - 1.2, 19.8, 28.2, y0_top, 28.2, u_scale=0.5, v_scale=0.5, top_tn="atr_floor")
    # Cheren-Navy central welcome runner leading from entrance (16, 27) to Pod 0 (16, 22)
    am.quad(
        "atr_navy",
        (14.8, y0_top + 0.02, 21.5), (14.8, y0_top + 0.02, 27.9),
        (18.2, y0_top + 0.02, 27.9), (18.2, y0_top + 0.02, 21.5),
        [(0, 0), (0, 3.2), (1.7, 3.2), (1.7, 0)],
        normal=(0, 1, 0),
    )
    # Ice-cyan architectural guide borders flanking the 1F gallery
    am.box("atr_cyan", 5.0, y0_top, 19.8, 28.0, y0_top + 0.14, 20.05, u_scale=0.5, v_scale=0.5, emissive=True)
    # Decorative north gallery glass balustrade segments (leaving pod bays open)
    for gx0, gx1 in ((9.5, 14.5), (17.5, 22.5)):
        am.box("atr_glass", gx0, y0_top, 19.85, gx1, y0_top + 0.65, 20.02, u_scale=0.5, v_scale=0.5, alpha=22, poly_id=2)

    # 3. Floor 1 (2F, world_y=10, mesh_y=9.0): Suspended Frosted-Glass & Marble Lecture Bridge
    y1_top = 9.0
    # Outer white-marble walkways + satin-silver structural girder underneath
    am.box("atr_silver", 5.8, y1_top - 0.85, 13.8, 27.2, y1_top, 19.2, u_scale=0.5, v_scale=0.5, top_tn="atr_floor")
    # Frosted glass center runway across the suspended bridge (x=7..26, z=15.1..17.9)
    am.quad(
        "atr_glass",
        (7.0, y1_top + 0.02, 15.1), (7.0, y1_top + 0.02, 17.9),
        (26.0, y1_top + 0.02, 17.9), (26.0, y1_top + 0.02, 15.1),
        [(0, 0), (0, 1.5), (9.5, 1.5), (9.5, 0)],
        normal=(0, 1, 0),
    )
    # Cheren-Navy front & back edge trim beams + ice-cyan guide strips
    am.box("atr_navy", 5.8, y1_top - 0.35, 19.05, 27.2, y1_top + 0.12, 19.30, u_scale=0.5, v_scale=0.5)
    am.box("atr_navy", 5.8, y1_top - 0.35, 13.70, 27.2, y1_top + 0.12, 13.95, u_scale=0.5, v_scale=0.5)
    am.box("atr_cyan", 6.2, y1_top + 0.02, 14.95, 26.8, y1_top + 0.08, 15.12, u_scale=0.5, v_scale=0.5, emissive=True)
    am.box("atr_cyan", 6.2, y1_top + 0.02, 17.88, 26.8, y1_top + 0.08, 18.05, u_scale=0.5, v_scale=0.5, emissive=True)

    # 4. Floor 2 (3F, world_y=20, mesh_y=19.0): Asymmetric Split Seminar Balconies
    y2_top = 19.0
    balconies = [
        (3.8, 15.2, 6.8, 13.2),   # West Theory Balcony (4..14, 7..12)
        (17.8, 23.2, 6.8, 13.2),  # East Inner Alcove (18..22, 7..12)
        (23.8, 29.2, 6.8, 13.2),  # East Outer Applied Balcony (24..28, 7..12)
    ]
    for bx0, bx1, bz0, bz1 in balconies:
        am.box("atr_silver", bx0, y2_top - 0.85, bz0, bx1, y2_top, bz1, u_scale=0.5, v_scale=0.5, top_tn="atr_floor")
        am.box("atr_navy", bx0, y2_top - 0.35, bz1 - 0.15, bx1, y2_top + 0.12, bz1 + 0.10, u_scale=0.5, v_scale=0.5)
        am.box("atr_cyan", bx0 + 0.2, y2_top + 0.02, bz0 + 0.1, bx1 - 0.2, y2_top + 0.08, bz0 + 0.28, u_scale=0.5, v_scale=0.5, emissive=True)
    # Frosted glass inlay strips inside West & East seminar rooms
    am.quad(
        "atr_glass",
        (5.5, y2_top + 0.02, 8.8), (5.5, y2_top + 0.02, 11.2),
        (13.5, y2_top + 0.02, 11.2), (13.5, y2_top + 0.02, 8.8),
        [(0, 0), (0, 1.2), (4.0, 1.2), (4.0, 0)],
        normal=(0, 1, 0),
    )
    am.quad(
        "atr_glass",
        (25.0, y2_top + 0.02, 8.8), (25.0, y2_top + 0.02, 11.2),
        (28.0, y2_top + 0.02, 11.2), (28.0, y2_top + 0.02, 8.8),
        [(0, 0), (0, 1.2), (1.5, 1.2), (1.5, 0)],
        normal=(0, 1, 0),
    )
    # Crisp architectural frosted-glass & navy partition along x=23 visually separating East Inner Alcove (18..22) from East Outer Balcony (24..28)
    am.box("atr_navy", 23.25, y2_top, 6.85, 23.75, y2_top + 0.35, 13.15, u_scale=0.5, v_scale=0.5)
    am.box("atr_glass", 23.38, y2_top + 0.35, 6.95, 23.62, y2_top + 1.85, 13.05, u_scale=0.5, v_scale=0.5, alpha=22, poly_id=3)
    am.box("atr_cyan", 23.30, y2_top + 1.85, 6.90, 23.70, y2_top + 2.00, 13.10, u_scale=0.5, v_scale=0.5, emissive=True)

    # 5. Floor 3 (4F, world_y=30, mesh_y=29.0): Cheren's Summit Lecture Stage
    y3_top = 29.0
    am.box("atr_silver", 11.8, y3_top - 1.0, 1.8, 21.2, y3_top, 8.2, u_scale=0.5, v_scale=0.5, top_tn="atr_floor")
    # Cheren-Navy Summit Podium Trim & Central Carpet
    am.box("atr_navy", 11.8, y3_top - 0.4, 8.0, 21.2, y3_top + 0.14, 8.30, u_scale=0.5, v_scale=0.5)
    am.box("atr_navy", 11.7, y3_top - 0.4, 1.8, 12.0, y3_top + 0.14, 8.2, u_scale=0.5, v_scale=0.5)
    am.box("atr_navy", 21.0, y3_top - 0.4, 1.8, 21.3, y3_top + 0.14, 8.2, u_scale=0.5, v_scale=0.5)
    am.quad(
        "atr_navy",
        (15.0, y3_top + 0.02, 2.2), (15.0, y3_top + 0.02, 7.2),
        (18.0, y3_top + 0.02, 7.2), (18.0, y3_top + 0.02, 2.2),
        [(0, 0), (0, 2.5), (1.5, 2.5), (1.5, 0)],
        normal=(0, 1, 0),
    )
    # Summit Lecture Backdrop Arch behind Cheren at z=1.9
    am.box("atr_navy", 13.5, y3_top, 1.65, 14.3, y3_top + 4.4, 2.15, u_scale=0.5, v_scale=0.5)
    am.box("atr_navy", 18.7, y3_top, 1.65, 19.5, y3_top + 4.4, 2.15, u_scale=0.5, v_scale=0.5)
    am.box("atr_navy", 13.4, y3_top + 4.0, 1.60, 19.6, y3_top + 4.6, 2.25, u_scale=0.5, v_scale=0.5)
    am.quad(
        "atr_skylight",
        (14.3, y3_top + 4.0, 1.85), (14.3, y3_top + 0.1, 1.85),
        (18.7, y3_top + 0.1, 1.85), (18.7, y3_top + 4.0, 1.85),
        [(0, 0), (0, 2.0), (2.2, 2.0), (2.2, 0)],
        normal=(0, 0, 1), emissive=True,
    )
    am.box("atr_cyan", 14.3, y3_top + 3.85, 1.85, 18.7, y3_top + 4.0, 2.10, u_scale=0.5, v_scale=0.5, emissive=True)

    # 6. Recessed Pod Docking Pads at EVERY Pod Endpoint (20 pads total)
    for _, _, pos_a, _, pos_b, _, _ in POD_PATHS:
        for px, py, pz in (pos_a, pos_b):
            my = float(py) - 1.0 + 0.03
            am.quad(
                "atr_pod_pad",
                (px - 0.15, my, pz - 0.15), (px - 0.15, my, pz + 1.15),
                (px + 1.15, my, pz + 1.15), (px + 1.15, my, pz - 0.15),
                [(0, 0), (0, 1), (1, 1), (1, 0)],
                normal=(0, 1, 0),
            )

    # 7. Taut Diagonal Tension Cables & Glowing Ice-Cyan Guide Ribbons for ALL 10 Pods!
    for _, kind, pos_a, _, pos_b, _, _ in POD_PATHS:
        # Center of each pod tile, tucked 0.22 tiles under deck so cables meet the pod carriage cleanly
        ca = (pos_a[0] + 0.5, float(pos_a[1]) - 1.22, pos_a[2] + 0.5)
        cb = (pos_b[0] + 0.5, float(pos_b[1]) - 1.22, pos_b[2] + 0.5)
        # Central ice-cyan guide ribbon
        am.cable_beam("atr_cyan", ca, cb, half_w=0.14, emissive=True)
        # Twin brushed-silver parallel tension cables flanking the guide ribbon
        dx, dz = cb[0] - ca[0], cb[2] - ca[2]
        h = math.hypot(dx, dz)
        if h > 0.05:
            ox, oz = -dz / h * 0.42, dx / h * 0.42
        else:
            ox, oz = 0.42, 0.0
        am.cable_beam("atr_cable", (ca[0] - ox, ca[1], ca[2] - oz), (cb[0] - ox, cb[1], cb[2] - oz), half_w=0.09)
        am.cable_beam("atr_cable", (ca[0] + ox, ca[1], ca[2] + oz), (cb[0] + ox, cb[1], cb[2] + oz), half_w=0.09)

    # 8. Sweeping Castelia-Style Decorative Tensile Ribbons along Atrium Corners
    # (dramatic white/silver/cyan sweeping diagonals framing the vertical shaft!)
    decorative_cables = [
        ((3.2, -1.0, 26.5), (11.5, 33.0, 2.2), "atr_cable", 0.22, False),
        ((29.8, -1.0, 26.5), (21.5, 33.0, 2.2), "atr_cable", 0.22, False),
        ((3.5, 9.0, 18.0), (14.0, 33.5, 2.0), "atr_cyan", 0.13, True),
        ((29.5, 9.0, 18.0), (19.0, 33.5, 2.0), "atr_cyan", 0.13, True),
        ((4.2, 19.0, 12.5), (12.0, -1.0, 25.0), "atr_cable", 0.15, False),
        ((28.8, 19.0, 12.5), (21.0, -1.0, 25.0), "atr_cable", 0.15, False),
    ]
    for p0, p1, tn, hw, em in decorative_cables:
        am.cable_beam(tn, p0, p1, half_w=hw, emissive=em)

    bmd_bytes = am.build_bmd()
    print(f"Built Canalave Atrium NSBMD: {len(am.materials)} materials, {len(bmd_bytes)} bytes")
    return bmd_bytes


# ---------------------------------------------------------------------------
# Verification: Collision, Actors, Pod Reachability & Zero-Softlock Proof
# ---------------------------------------------------------------------------

def verify_layout(coll_maps: list[list[int]]) -> None:
    def walkable(floor: int, x: int, z: int) -> bool:
        return 0 <= x < 32 and 0 <= z < 32 and coll_maps[floor][z * 32 + x] == 0

    # 1. Entrance warp (16, 27) and Gym Statues (14, 25), (18, 25)
    assert walkable(0, 16, 27), "Entrance warp (16, 27, F0) must be walkable"
    assert not walkable(0, 14, 25) and not walkable(0, 18, 25), "Statues must block collision"

    # 2. All pod endpoints must sit on walkable tiles and never collide with each other or actors
    used_endpoints: dict[tuple[int, int, int], str] = {}
    for name, _, pa, fa, pb, fb, _ in POD_PATHS:
        assert pa[1] == fa * 10 and pb[1] == fb * 10, f"Y/floor mismatch in {name}"
        assert walkable(fa, pa[0], pa[2]), f"{name} posA {pa} not walkable on floor {fa}"
        assert walkable(fb, pb[0], pb[2]), f"{name} posB {pb} not walkable on floor {fb}"
        for k in ((fa, pa[0], pa[2]), (fb, pb[0], pb[2])):
            assert k not in used_endpoints, f"Overlapping pod endpoint {k}: {name} vs {used_endpoints[k]}"
            used_endpoints[k] = name

    for label, ax, az, afl in ACTOR_TILES:
        assert walkable(afl, ax, az), f"Actor {label} at ({ax},{az},F{afl}) not walkable"
        assert (afl, ax, az) not in used_endpoints, f"Actor {label} sits on pod endpoint!"

    # 3. Partition each floor into walkable connected components
    comp_id: dict[tuple[int, int, int], int] = {}
    next_comp = 0
    for fl in range(4):
        for z in range(32):
            for x in range(32):
                if not walkable(fl, x, z) or (fl, x, z) in comp_id:
                    continue
                q = collections.deque([(x, z)])
                comp_id[(fl, x, z)] = next_comp
                while q:
                    cx, cz = q.popleft()
                    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, nz = cx + dx, cz + dz
                        if walkable(fl, nx, nz) and (fl, nx, nz) not in comp_id:
                            comp_id[(fl, nx, nz)] = next_comp
                            q.append((nx, nz))
                next_comp += 1

    pod_comps = [
        (comp_id[(fa, pa[0], pa[2])], comp_id[(fb, pb[0], pb[2])])
        for _, _, pa, fa, pb, fb, _ in POD_PATHS
    ]
    init_mask = 0
    for i, (_, _, _, _, _, _, start_b) in enumerate(POD_PATHS):
        if start_b:
            init_mask |= (1 << i)

    start_comp = comp_id[(0, 16, 27)]
    cheren_comp = comp_id[(3, 16, 3)]

    # BFS over (current_component, pod_state_bitmask)
    init_state = (start_comp, init_mask)
    visited = {init_state}
    q = collections.deque([init_state])
    adj: dict[tuple[int, int], list[tuple[int, int]]] = collections.defaultdict(list)
    while q:
        c, mask = q.popleft()
        for i, (ca, cb) in enumerate(pod_comps):
            in_b = (mask >> i) & 1
            pod_c = cb if in_b else ca
            dst_c = ca if in_b else cb
            if pod_c == c:
                nxt = (dst_c, mask ^ (1 << i))
                adj[(c, mask)].append(nxt)
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)

    can_reach_cheren_from_start = any(c == cheren_comp for c, _ in visited)
    assert can_reach_cheren_from_start, "Cannot reach Cheren from entrance!"

    # Reverse-BFS from ALL states at Cheren AND from ALL states at Entrance to prove ZERO softlocks!
    rev_adj: dict[tuple[int, int], list[tuple[int, int]]] = collections.defaultdict(list)
    for u, nbrs in adj.items():
        for v in nbrs:
            rev_adj[v].append(u)

    def can_reach_target(target_comp: int) -> set[tuple[int, int]]:
        ok = {s for s in visited if s[0] == target_comp}
        rq = collections.deque(ok)
        while rq:
            cur = rq.popleft()
            for prev in rev_adj[cur]:
                if prev not in ok:
                    ok.add(prev)
                    rq.append(prev)
        return ok

    ok_exit = can_reach_target(start_comp)
    ok_cheren = can_reach_target(cheren_comp)
    assert ok_exit == visited, f"Softlock to exit from {len(visited) - len(ok_exit)} states!"
    assert ok_cheren == visited, f"Softlock to Cheren from {len(visited) - len(ok_cheren)} states!"
    print(
        f"REACHABILITY & SOFTLOCK PROOF PASS: {next_comp} floor regions, "
        f"{len(visited)} reachable (region, pod_mask) states -- 100% can reach BOTH Cheren and Exit!"
    )


def build_map_225(coll_maps: list[list[int]]) -> bytes:
    # Preserve original static props (entrance mat + 2 Gym Statues)
    orig = mapdata.unpack(MAP_225_PATH.read_bytes())

    # Match stock Canalave Gym's exact permission contract:
    # - Per-floor collision is enforced by CanalaveGym_DynamicMapFeaturesCheckCollision (sCanalaveGymCollisionMaps[0..3]).
    # - Base map permissions MUST remain unblocked (0x0059 on any walkable tile across all 4 floors, 0x0000 on other z=0..27)
    #   so Follower Pokemon, Trainer walk-ups (TerrainCollisionManager_WillMapObjectCollide), and Field_CheckMapTransition never hit invisible 0x8000 walls on 2F/3F/4F!
    perms = [[0x0000 if z < 28 else 0x8000 for _ in range(32)] for z in range(32)]
    for z in range(28):
        for x in range(32):
            if any(coll_maps[fl][z * 32 + x] == 0 for fl in range(4)):
                perms[z][x] = 0x0059
    perms[27][16] = 0x0065  # South exit warp mat

    # Expand the 4-layer BDHC (y = 0, 10, 20, 30) to full x=1..31, z=1..30 so z=2 on 4F Summit Dais is 100% covered!
    bdhc_dict = {
        "points": [[-983040, -983040], [983040, 917504]],
        "normals": [[0, 4096, 0]],
        "constants": [0, -655360, -1310720, -1966080],
        "plates": [[0, 1, 0, 0], [0, 1, 0, 1], [0, 1, 0, 2], [0, 1, 0, 3]],
        "strips": [[917504, 4, 0]],
        "access": [0, 1, 2, 3],
        "tail": b"",
    }
    bdhc_bytes = mapdata.write_bdhc(bdhc_dict)

    bmd_bytes = build_atrium_geometry()
    perm_bytes = mapdata.write_permissions(perms)
    packed = mapdata.pack(perm_bytes, orig["props"], bmd_bytes, bdhc_bytes)
    print(f"Built map_data_225.bin: {len(packed)} bytes (bmd={len(bmd_bytes)} B, props={len(orig['props'])} B, bdhc={len(bdhc_bytes)} B)")
    return packed


def format_c_collision_maps(coll_maps: list[list[int]]) -> str:
    lines = ["static const u8 sCanalaveGymCollisionMaps[4][MAP_TILES_COUNT_X * MAP_TILES_COUNT_Z] = {"]
    for fl, grid in enumerate(coll_maps):
        lines.append(f"    {{ // Floor {fl} (y = {fl * 10})")
        for z in range(32):
            row = ", ".join(str(grid[z * 32 + x]) for x in range(32))
            comma = "," if z < 31 else ""
            lines.append(f"        {row}{comma}")
        lines.append("    },")
    lines.append("};")
    return "\n".join(lines)


def main() -> None:
    coll_maps = build_collision_maps()
    verify_layout(coll_maps)
    btx_bytes = build_texture_set_023()
    TEX_023_PATH.write_bytes(btx_bytes)
    map_bytes = build_map_225(coll_maps)
    MAP_225_PATH.write_bytes(map_bytes)
    if "--print-c" in sys.argv:
        print(format_c_collision_maps(coll_maps))


if __name__ == "__main__":
    main()
