"""Extract a BDSP 3D battle arena ground prefab (e.g. g005 Forest) to a self-contained glTF 2.0 (.glb)."""

from __future__ import annotations

import argparse
import math
import os
import re
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
import UnityPy
from UnityPy.helpers import MeshHelper

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from gltf_writer import (
    COMP_FLOAT,
    COMP_UNSIGNED_INT,
    COMP_UNSIGNED_SHORT,
    GlbBuilder,
    TARGET_ARRAY_BUFFER,
    TARGET_ELEMENT_ARRAY_BUFFER,
    WRAP_REPEAT,
)
from unity_anim import lh_to_rh_mat4, mat4_from_trs_rh

# Canonical biome stem -> BDSP Environments/bg/arenas/ground/<id>
ARENA_BIOME_MAP: dict[str, str] = {
    "plain_route": "g001",
    "forest": "g005",
    "water_lake": "g009",
    "mountain_cave": "g006",
    "snow": "g017",
    "city": "g008",
    "indoors_gym": "g024",
    "distortion_world": "g037",
}

# Specialized Sinnoh BDSP arenas (8 Gyms, 4 Elite Four + Champion Cynthia, and iconic landmarks)
SPECIAL_ARENA_IDS: tuple[str, ...] = (
    # All 8 Sinnoh Gyms
    "g024",  # Oreburgh Gym (Rock)
    "g025",  # Eterna Gym (Grass)
    "g026",  # Veilstone Gym (Fighting)
    "g027",  # Pastoria Gym (Water)
    "g028",  # Hearthome Gym (Ghost)
    "g029",  # Canalave Gym (Steel)
    "g030",  # Snowpoint Gym (Ice)
    "g031",  # Sunyshore Gym (Electric)
    # All 4 Elite Four Chambers + Champion Cynthia
    "g038",  # Aaron
    "g039",  # Bertha
    "g040",  # Flint
    "g041",  # Lucian
    "g042",  # Cynthia
    # Iconic Sinnoh Landmarks
    "g036",  # Spear Pillar / Distortion World star-void
    "g046",  # Battle Tower / Frontier
    "g016",  # Team Galactic HQ / Lab
    "g017",  # Great Marsh
    "g004",  # Floaroma Flower Meadow
    "g052",  # Crystal Cavern
    "g055",  # Ice Cavern / Snowpoint Temple
)

# Indoor / cosmic / cavern arenas that should carry a matching sky/ceiling dome so bright outdoor
# sky never leaks above walls or behind star-void platforms. Outdoor arenas (g001, g004, g005,
# g008..g011, g017, g020, g044, g058, g067, g068, g071..g078) omit it so Dazzling Platinum's
# dynamic time-of-day sky dome renders instead.
SPECIAL_SKY_PRESETS: dict[str, tuple[tuple[int, int, int], tuple[int, int, int], bool]] = {
    # ground_id: (horizon_rgb, zenith_rgb, add_stars)
    # Caves, Factory, Lake Caverns, Indoors, Snowpoint Temple, Old Chateau, Lost Tower, Battle Base
    "g002": ((48, 52, 60), (24, 28, 34), False),    # Factory (Valley Windworks / Fuego Ironworks)
    "g006": ((30, 32, 42), (14, 16, 22), False),    # Cave (Oreburgh Gate / Ravaged Path / Mt. Coronet)
    "g007": ((24, 34, 48), (12, 18, 28), False),    # Cave Water
    "g012": ((26, 36, 56), (12, 18, 32), False),    # Verity Cavern
    "g013": ((28, 34, 52), (14, 18, 30), False),    # Valor Cavern
    "g014": ((30, 42, 62), (14, 22, 36), False),    # Acuity Cavern
    "g015": ((62, 52, 42), (34, 28, 22), False),    # Indoors Wood
    "g016": ((28, 38, 48), (14, 20, 28), False),    # Indoors Tile / Team Galactic HQ
    "g018": ((32, 44, 62), (16, 22, 36), False),    # Snowpoint Temple
    "g021": ((34, 26, 44), (14, 10, 22), False),    # Old Chateau
    "g022": ((36, 34, 50), (16, 16, 28), False),    # Lost Tower
    "g023": ((52, 54, 62), (26, 28, 34), False),    # Battle Base / Trainer School
    # All 8 Sinnoh Gyms (Leader)
    "g024": ((44, 34, 28), (22, 18, 16), False),    # Oreburgh Rock Gym
    "g025": ((42, 68, 52), (24, 42, 34), False),    # Eterna Grass Gym
    "g026": ((48, 38, 34), (24, 20, 20), False),    # Veilstone Fighting Gym
    "g027": ((34, 58, 76), (18, 34, 48), False),    # Pastoria Water Gym
    "g028": ((34, 26, 52), (16, 12, 28), False),    # Hearthome Ghost Gym
    "g029": ((38, 46, 58), (20, 24, 34), False),    # Canalave Steel Gym
    "g030": ((48, 72, 102), (22, 36, 58), False),   # Snowpoint Ice Gym
    "g031": ((44, 48, 62), (22, 26, 38), False),    # Sunyshore Electric Gym
    # Team Galactic & Spear Pillar
    "g032": ((24, 28, 52), (8, 10, 24), True),      # Team Galactic Grunt
    "g033": ((22, 34, 56), (8, 12, 26), True),      # Team Galactic Saturn
    "g034": ((42, 22, 48), (14, 8, 22), True),      # Team Galactic Mars
    "g035": ((36, 22, 54), (12, 8, 24), True),      # Team Galactic Jupiter
    "g036": ((24, 16, 48), (6, 6, 20), True),       # Cyrus / Distortion World star-void
    "g037": ((46, 38, 72), (14, 14, 34), True),     # Spear Pillar (Summit)
    # Elite Four + Champion Cynthia
    "g038": ((34, 56, 46), (16, 30, 26), False),    # E4 Aaron
    "g039": ((58, 42, 32), (28, 20, 16), False),    # E4 Bertha
    "g040": ((66, 34, 24), (32, 16, 14), False),    # E4 Flint
    "g041": ((46, 32, 68), (20, 14, 36), False),    # E4 Lucian
    "g042": ((26, 34, 58), (12, 16, 32), False),    # Champion Cynthia
    # Battle Tower, Ramanas Distortion, Colosseum
    "g043": ((56, 58, 68), (28, 30, 38), False),    # Battle Tower
    "g045": ((30, 20, 52), (10, 8, 24), True),      # Pal Park 2 / Distortion Chamber
    "g046": ((56, 50, 44), (28, 26, 26), False),    # Colosseum / Battle Frontier
    # Grand Underground Hideaways & Deep Caves
    "g047": ((36, 30, 28), (16, 14, 14), False),    # Underground Generic Base
    "g048": ((30, 44, 34), (14, 22, 18), False),    # Underground Grassland Cave
    "g049": ((24, 40, 56), (12, 20, 32), False),    # Underground Fountainspring Cave
    "g050": ((46, 36, 28), (22, 18, 14), False),    # Underground Rocky / Sand Cave
    "g051": ((58, 24, 18), (24, 10, 10), False),    # Underground Volcanic / Stark Mountain Cave
    "g052": ((26, 24, 46), (12, 12, 26), False),    # Underground Crystal Cavern
    "g053": ((28, 38, 32), (14, 20, 16), False),    # Underground Swamp Cave
    "g054": ((38, 48, 64), (18, 24, 36), False),    # Underground Whiteout / Snow Cave
    "g055": ((28, 42, 64), (12, 20, 36), False),    # Underground Glacial / Ice Cavern
    "g056": ((26, 28, 38), (12, 14, 20), False),    # Deep Cave (Victory Road / Iron Island / Wayward)
    # All 8 Sinnoh Gyms (Trainer Variants)
    "g059": ((44, 34, 28), (22, 18, 16), False),    # Oreburgh Gym (Trainer)
    "g060": ((42, 68, 52), (24, 42, 34), False),    # Eterna Gym (Trainer)
    "g061": ((48, 38, 34), (24, 20, 20), False),    # Veilstone Gym (Trainer)
    "g062": ((34, 58, 76), (18, 34, 48), False),    # Pastoria Gym (Trainer)
    "g063": ((34, 26, 52), (16, 12, 28), False),    # Hearthome Gym (Trainer)
    "g064": ((38, 46, 58), (20, 24, 34), False),    # Canalave Gym (Trainer)
    "g065": ((48, 72, 102), (22, 36, 58), False),   # Snowpoint Gym (Trainer)
    "g066": ((44, 48, 62), (22, 26, 38), False),    # Sunyshore Gym (Trainer)
    # Spear Pillar 2 & Natural Cave
    "g069": ((40, 20, 62), (10, 8, 28), True),      # Spear Pillar 2 (Distorted)
    "g070": ((28, 30, 40), (14, 15, 22), False),    # Natural Cave (Mt. Coronet / Solaceon Ruins)
}

STRIP_ARENA_TOKENS = (
    "collider",
    "collision",
    "trigger",
    "shadow",
    "dummy",
    "debug",
    "sphere",
    "cover_p_",
    "cover_e_",
)
ARENA_SPATIAL_CELL_SIZE = 16.0  # 16m x 16m spatial cells for per-submesh AABB frustum & shadow culling (P3)


def _get_dict(prop: Any) -> dict[str, Any]:
    if isinstance(prop, dict):
        return prop
    return dict(prop)


def _unity_trs_mat4(tr: Any) -> np.ndarray:
    t = tr.m_LocalPosition
    q = tr.m_LocalRotation
    s = tr.m_LocalScale
    x, y, z, w = q.x, q.y, q.z, q.w
    R = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 0.0],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 0.0],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    S = np.diag([s.x, s.y, s.z, 1.0])
    T = np.eye(4, dtype=np.float64)
    T[0, 3], T[1, 3], T[2, 3] = t.x, t.y, t.z
    return T @ R @ S


def _yaw_mat4_rh(yaw_deg: float) -> np.ndarray:
    rad = math.radians(yaw_deg)
    c, s = math.cos(rad), math.sin(rad)
    return np.array(
        [
            [c, 0.0, s, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            [-s, 0.0, c, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


def _bake_ground_blend_texture(
    mat: Any,
    uv0_arr: np.ndarray,
    uv1_arr: np.ndarray,
    size: int = 1024,
) -> tuple[Image.Image, bool]:
    """Bake a BDSP 2-layer ground material (_MainTex soil + _LayerTex grass via _BlendTex on UV1).

    Returns (baked_rgba_image, use_uv1_as_texcoord).
    """
    tex_envs = _get_dict(mat.m_SavedProperties.m_TexEnvs)
    main_te = tex_envs.get("_MainTex")
    layer_te = tex_envs.get("_LayerTex")
    blend_te = tex_envs.get("_BlendTex")

    if not (
        main_te
        and main_te.m_Texture.path_id
        and layer_te
        and layer_te.m_Texture.path_id
        and blend_te
        and blend_te.m_Texture.path_id
        and uv1_arr is not None
        and len(uv1_arr) == len(uv0_arr)
    ):
        return None, False  # type: ignore[return-value]

    # Only bake when _MainTex and _LayerTex are actually different textures (e.g. Soil + Grass)
    if main_te.m_Texture.path_id == layer_te.m_Texture.path_id:
        return None, False  # type: ignore[return-value]

    soil_img = np.array(main_te.m_Texture.read().image.convert("RGBA"), dtype=np.float32)
    grass_img = np.array(layer_te.m_Texture.read().image.convert("RGBA"), dtype=np.float32)
    mask_img = np.array(
        blend_te.m_Texture.read().image.convert("RGBA").resize((size, size), Image.Resampling.BILINEAR),
        dtype=np.float32,
    )

    # Fit affine map uv0 = uv1 @ A + b so we can sample tiled soil & grass at each UV1 pixel
    X = np.hstack([uv1_arr.astype(np.float64), np.ones((len(uv1_arr), 1), dtype=np.float64)])
    coef, _, _, _ = np.linalg.lstsq(X, uv0_arr.astype(np.float64), rcond=None)

    # Build UV1 grid matching PNG layout (row 0 = top = Unity V=1)
    u1 = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float64) + 0.5 / size
    v1 = 1.0 - (np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float64) + 0.5 / size)
    UU1, VV1 = np.meshgrid(u1, v1)
    u0 = UU1 * coef[0, 0] + VV1 * coef[1, 0] + coef[2, 0]
    v0 = UU1 * coef[0, 1] + VV1 * coef[1, 1] + coef[2, 1]

    msx, msy = float(main_te.m_Scale.x), float(main_te.m_Scale.y)
    mox, moy = float(main_te.m_Offset.x), float(main_te.m_Offset.y)
    lsx, lsy = float(layer_te.m_Scale.x), float(layer_te.m_Scale.y)
    lox, loy = float(layer_te.m_Offset.x), float(layer_te.m_Offset.y)

    sh, sw = soil_img.shape[:2]
    gh, gw = grass_img.shape[:2]

    su = np.floor(((u0 * msx + mox) % 1.0) * sw).astype(np.int32) % sw
    sv = np.floor(((1.0 - ((v0 * msy + moy) % 1.0)) % 1.0) * sh).astype(np.int32) % sh
    gu = np.floor(((u0 * lsx + lox) % 1.0) * gw).astype(np.int32) % gw
    gv = np.floor(((1.0 - ((v0 * lsy + loy) % 1.0)) % 1.0) * gh).astype(np.int32) % gh

    soil_px = soil_img[sv, su, :3]
    grass_px = grass_img[gv, gu, :3]

    # BDSP GroundMask_01_M: R channel = soil/dirt clearing (yellow center R=1, G=1), green outer (R=0, G=1)
    # Keep a subtle natural blend matching BDSP's clearing (soft dusty-grass transition)
    soil_w = np.clip((mask_img[:, :, 0] / 255.0) * 0.45, 0.0, 1.0)[:, :, None]
    out_rgb = grass_px * (1.0 - soil_w) + soil_px * soil_w
    rgba = np.concatenate(
        [np.clip(out_rgb, 0, 255).astype(np.uint8), np.full((size, size, 1), 255, dtype=np.uint8)],
        axis=2,
    )
    return Image.fromarray(rgba, mode="RGBA"), True


def _append_special_sky_dome(
    builder: GlbBuilder,
    primitives: list[dict[str, Any]],
    ground_id: str,
    horizon_rgb: tuple[int, int, int],
    zenith_rgb: tuple[int, int, int],
    add_stars: bool = False,
) -> tuple[int, int]:
    """Append a matching indoor/cavern/cosmic sky dome submesh (`arena_sky_<id>`)."""
    w, h = 256, 128
    v_lin = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    # Top of texture (v=0) is zenith, bottom (v=1) is horizon/nadir
    zen = np.array(zenith_rgb, dtype=np.float32)
    hor = np.array(horizon_rgb, dtype=np.float32)
    t_curve = np.power(np.clip(1.0 - v_lin, 0.0, 1.0), 0.72)
    rgb = hor[None, None, :] * (1.0 - t_curve[:, :, None]) + zen[None, None, :] * t_curve[:, :, None]
    img_arr = np.broadcast_to(rgb, (h, w, 3)).copy()

    if add_stars:
        # Subtle cosmic nebula band + deterministic crisp starfield for Spear Pillar / Distortion World
        u_grid = np.linspace(0.0, 2.0 * math.pi, w, endpoint=False, dtype=np.float32)[None, :]
        neb = 0.5 + 0.5 * np.sin(u_grid * 2.0 + v_lin * 5.0) * np.cos(u_grid * 3.0 - v_lin * 3.0)
        band = np.exp(-((v_lin - 0.52) / 0.22) ** 2)
        img_arr[:, :, 0] += neb * band * 26.0
        img_arr[:, :, 1] += neb * band * 14.0
        img_arr[:, :, 2] += neb * band * 48.0

        rng = np.random.default_rng(36036)
        n_stars = 420
        sy = rng.integers(4, h - 8, size=n_stars)
        sx = rng.integers(0, w, size=n_stars)
        sb = rng.uniform(135.0, 255.0, size=n_stars)
        for i in range(n_stars):
            y0, x0, b0 = int(sy[i]), int(sx[i]), float(sb[i])
            tint = (1.0, 0.94, 0.84) if (i % 5 == 0) else ((0.82, 0.90, 1.0) if (i % 3 == 0) else (1.0, 1.0, 1.0))
            img_arr[y0, x0, 0] = min(255.0, img_arr[y0, x0, 0] + b0 * tint[0])
            img_arr[y0, x0, 1] = min(255.0, img_arr[y0, x0, 1] + b0 * tint[1])
            img_arr[y0, x0, 2] = min(255.0, img_arr[y0, x0, 2] + b0 * tint[2])
            if b0 > 220.0:
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    yy = max(0, min(h - 1, y0 + dy))
                    xx = (x0 + dx) % w
                    img_arr[yy, xx, 0] = min(255.0, img_arr[yy, xx, 0] + b0 * 0.35 * tint[0])
                    img_arr[yy, xx, 1] = min(255.0, img_arr[yy, xx, 1] + b0 * 0.35 * tint[1])
                    img_arr[yy, xx, 2] = min(255.0, img_arr[yy, xx, 2] + b0 * 0.35 * tint[2])

    rgba = np.concatenate(
        [np.clip(img_arr, 0, 255).astype(np.uint8), np.full((h, w, 1), 255, dtype=np.uint8)],
        axis=2,
    )
    sky_img = Image.fromarray(rgba, mode="RGBA")
    tex_idx = builder.add_texture_png(
        sky_img, f"arena_sky_{ground_id}_diffuse", wrap_s=WRAP_REPEAT, wrap_t=WRAP_REPEAT
    )
    mat_idx = builder.add_material(
        name=f"arena_sky_{ground_id}",
        base_color_tex=tex_idx,
        base_color_factor=[1.0, 1.0, 1.0, 1.0],
        alpha_mode="OPAQUE",
        double_sided=True,
        unlit=True,
    )

    slices, rings, radius = 24, 12, 68.0
    pos_list: list[list[float]] = []
    norm_list: list[list[float]] = []
    uv_list: list[list[float]] = []
    for r in range(rings + 1):
        t = r / rings
        elev = -0.35 + t * (math.pi * 0.5 + 0.35)
        ce, se = math.cos(elev), math.sin(elev)
        for s in range(slices + 1):
            u = s / slices
            phi = u * 2.0 * math.pi
            x, z = ce * math.cos(phi), ce * math.sin(phi)
            pos_list.append([x * radius, se * radius, z * radius])
            norm_list.append([-x, -se, -z])
            uv_list.append([u, 1.0 - t])

    idx_list: list[int] = []
    stride = slices + 1
    for r in range(rings):
        for s in range(slices):
            a = r * stride + s
            b = a + 1
            c = a + stride
            d = c + 1
            idx_list.extend([a, b, c, b, d, c])

    c_pos = np.array(pos_list, dtype=np.float32)
    c_norm = np.array(norm_list, dtype=np.float32)
    c_uv = np.array(uv_list, dtype=np.float32)
    c_idx = np.array(idx_list, dtype=np.uint16)

    pos_acc = builder.add_accessor(c_pos, COMP_FLOAT, "VEC3", TARGET_ARRAY_BUFFER, include_minmax=True)
    norm_acc = builder.add_accessor(c_norm, COMP_FLOAT, "VEC3", TARGET_ARRAY_BUFFER)
    uv_acc = builder.add_accessor(c_uv, COMP_FLOAT, "VEC2", TARGET_ARRAY_BUFFER)
    idx_acc = builder.add_accessor(c_idx, COMP_UNSIGNED_SHORT, "SCALAR", TARGET_ELEMENT_ARRAY_BUFFER)
    primitives.append(
        {
            "attributes": {"POSITION": pos_acc, "NORMAL": norm_acc, "TEXCOORD_0": uv_acc},
            "indices": idx_acc,
            "material": mat_idx,
        }
    )
    return len(c_pos), len(c_idx) // 3


def extract_arena_glb(
    aa_root: str,
    biome: str,
    out_glb_path: str,
    yaw_deg: float = 0.0,
) -> dict[str, Any]:
    """Extract a BDSP battle arena ground prefab to a batched, static RH glTF 2.0 (.glb)."""
    is_special = biome not in ARENA_BIOME_MAP
    ground_id = ARENA_BIOME_MAP.get(biome, biome)
    bundle_path = os.path.join(aa_root, "Environments/bg/arenas/ground", ground_id)
    if not os.path.isfile(bundle_path):
        raise FileNotFoundError(f"Arena bundle not found: {bundle_path}")

    env = UnityPy.load(bundle_path)
    objs = {o.path_id: o for o in env.objects}
    transforms = {o.path_id: o.read() for o in env.objects if o.type.name == "Transform"}
    roots = [pid for pid, tr in transforms.items() if tr.m_Father.path_id == 0]

    # Compute Unity world matrices
    world_u: dict[int, np.ndarray] = {}

    def walk_u(pid: int, parent_m: np.ndarray) -> None:
        tr = transforms[pid]
        wm = parent_m @ _unity_trs_mat4(tr)
        world_u[pid] = wm
        for ch in tr.m_Children:
            if ch.path_id in transforms:
                walk_u(ch.path_id, wm)

    for r in roots:
        walk_u(r, np.eye(4, dtype=np.float64))

    yaw_m = _yaw_mat4_rh(yaw_deg)

    # Group geometry by material path_id so we emit minimal draw calls (1 primitive per material)
    mat_buckets: dict[int, dict[str, Any]] = {}
    ground_y_samples: list[float] = []
    mesh_count = 0

    for obj in env.objects:
        if obj.type.name != "MeshRenderer":
            continue
        mr = obj.read()
        go = mr.m_GameObject.read()
        if not go.m_IsActive or not mr.m_Enabled:
            continue
        lname = go.m_Name.lower()
        if any(tok in lname for tok in STRIP_ARENA_TOKENS):
            continue

        tr_pid = None
        mf = None
        for comp in go.m_Component:
            cobj = objs.get(comp.component.path_id)
            if cobj is None:
                continue
            if cobj.type.name == "Transform":
                tr_pid = cobj.path_id
            elif cobj.type.name == "MeshFilter":
                mf = cobj.read()
        if tr_pid is None or mf is None or not mf.m_Mesh.path_id:
            continue

        mesh = mf.m_Mesh.read()
        if any(tok in mesh.m_Name.lower() for tok in STRIP_ARENA_TOKENS):
            continue

        mh = MeshHelper.MeshHandler(mesh)
        mh.process()
        if not mh.m_Vertices:
            continue

        verts_u = np.array(mh.m_Vertices, dtype=np.float64)[:, :3]
        norms_u = (
            np.array(mh.m_Normals, dtype=np.float64)[:, :3]
            if (mh.m_Normals and len(mh.m_Normals) == len(verts_u))
            else np.tile(np.array([[0.0, 1.0, 0.0]], dtype=np.float64), (len(verts_u), 1))
        )
        uv0_u = (
            np.array(mh.m_UV0, dtype=np.float32)[:, :2]
            if (mh.m_UV0 and len(mh.m_UV0) == len(verts_u))
            else np.zeros((len(verts_u), 2), dtype=np.float32)
        )
        uv1_u = (
            np.array(mh.m_UV1, dtype=np.float32)[:, :2]
            if (mh.m_UV1 and len(mh.m_UV1) == len(verts_u))
            else None
        )

        # Unity world -> RH world -> optional yaw
        wm_rh = yaw_m @ lh_to_rh_mat4(world_u[tr_pid])
        det = float(np.linalg.det(wm_rh[:3, :3]))
        pos_rh = verts_u.copy()
        pos_rh[:, 0] = -pos_rh[:, 0]
        pos_w = (pos_rh @ wm_rh[:3, :3].T) + wm_rh[:3, 3]

        norm_rh = norms_u.copy()
        norm_rh[:, 0] = -norm_rh[:, 0]
        inv_t = np.linalg.inv(wm_rh[:3, :3]).T if abs(det) > 1e-12 else wm_rh[:3, :3]
        norm_w = norm_rh @ inv_t.T
        nlen = np.linalg.norm(norm_w, axis=1, keepdims=True)
        norm_w = np.where(nlen > 1e-6, norm_w / np.maximum(nlen, 1e-6), np.array([0.0, 1.0, 0.0]))

        tris_by_sm = mh.get_triangles()
        mats = [mp.read() if mp.path_id else None for mp in mr.m_Materials]
        mesh_count += 1

        for smi, sm_tris in enumerate(tris_by_sm):
            if not sm_tris:
                continue
            mat_obj = mats[smi] if smi < len(mats) else None
            mat_pid = mr.m_Materials[smi].path_id if smi < len(mr.m_Materials) else 0
            mname = mat_obj.m_Name if mat_obj else "default"

            # Record clearing ground/floor Y near center
            if "ground" in mname.lower() or "floor" in mname.lower():
                r2 = pos_w[:, 0] ** 2 + pos_w[:, 2] ** 2
                near = r2 < 100.0
                if np.any(near):
                    ground_y_samples.extend(pos_w[near, 1].tolist())

            b = mat_buckets.setdefault(
                mat_pid,
                {
                    "mat_obj": mat_obj,
                    "name": mname,
                    "pos": [],
                    "norm": [],
                    "uv0": [],
                    "uv1": [],
                    "has_uv1": True,
                    "idx": [],
                    "v_offset": 0,
                },
            )

            tri_arr = np.array(sm_tris, dtype=np.uint32)
            # LH->RH flips winding; negative determinant scale flips it back
            if det >= 0.0:
                tri_arr = tri_arr[:, [0, 2, 1]]

            uniq, inv = np.unique(tri_arr.ravel(), return_inverse=True)
            b["pos"].append(pos_w[uniq].astype(np.float32))
            b["norm"].append(norm_w[uniq].astype(np.float32))
            b["uv0"].append(uv0_u[uniq].astype(np.float32))
            if uv1_u is not None:
                b["uv1"].append(uv1_u[uniq].astype(np.float32))
            else:
                b["has_uv1"] = False
            b["idx"].append(inv.astype(np.uint32) + b["v_offset"])
            b["v_offset"] += len(uniq)

    # Shift clearing floor to exact Y = 0 if needed
    ground_y = float(np.median(ground_y_samples)) if ground_y_samples else 0.0

    builder = GlbBuilder()
    primitives: list[dict[str, Any]] = []
    decoded_textures: list[tuple[str, Image.Image]] = []
    total_verts = 0
    total_tris = 0
    all_min = np.array([1e9, 1e9, 1e9], dtype=np.float64)
    all_max = np.array([-1e9, -1e9, -1e9], dtype=np.float64)

    for mat_pid, b in sorted(mat_buckets.items(), key=lambda kv: kv[1]["name"]):
        mat_obj = b["mat_obj"]
        mname = b["name"]
        pos = np.concatenate(b["pos"], axis=0)
        if abs(ground_y) > 1e-4:
            pos[:, 1] -= ground_y
        norm = np.concatenate(b["norm"], axis=0)
        uv0 = np.concatenate(b["uv0"], axis=0)
        uv1 = np.concatenate(b["uv1"], axis=0) if (b["has_uv1"] and b["uv1"]) else None
        indices = np.concatenate(b["idx"], axis=0)

        all_min = np.minimum(all_min, pos.min(axis=0))
        all_max = np.maximum(all_max, pos.max(axis=0))
        total_tris += len(indices) // 3

        # Resolve material texture, UV transform, alpha mode, doubleSided, unlit, emissive
        img = None
        use_uv1 = False
        usx, usy, uox, uoy = 1.0, 1.0, 0.0, 0.0
        alpha_mode = "OPAQUE"
        alpha_cutoff = None
        double_sided = False
        base_color_factor = [1.0, 1.0, 1.0, 1.0]
        emissive_factor = None
        unlit = False
        lmname = mname.lower()

        if mat_obj is not None:
            fl = _get_dict(mat_obj.m_SavedProperties.m_Floats)
            cols = _get_dict(mat_obj.m_SavedProperties.m_Colors)
            tex_envs = _get_dict(mat_obj.m_SavedProperties.m_TexEnvs)
            dst_blend = float(fl.get("_DstBlend", 0.0))
            z_write = float(fl.get("_ZWrite", 1.0))
            if float(fl.get("_AlphaClip", 0.0)) >= 0.5:
                alpha_mode = "MASK"
                alpha_cutoff = float(fl.get("_Cutoff", 0.5))
            if float(fl.get("_Cull", 2.0)) < 0.5:
                double_sided = True

            # Try baked soil+grass ground mask blend first
            baked_img, use_uv1 = _bake_ground_blend_texture(mat_obj, uv0, uv1) if uv1 is not None else (None, False)
            if baked_img is not None:
                img = baked_img
            else:
                te = tex_envs.get("_MainTex")
                if not te or not te.m_Texture.path_id:
                    te = tex_envs.get("_LayerTex")
                if (not te or not te.m_Texture.path_id) and is_special:
                    te = tex_envs.get("_EmissionTex")
                if te and te.m_Texture.path_id:
                    img = te.m_Texture.read().image.convert("RGBA")
                    usx, usy = float(te.m_Scale.x), float(te.m_Scale.y)
                    uox, uoy = float(te.m_Offset.x), float(te.m_Offset.y)

            col_c = cols.get("_Color")
            em_c = cols.get("_EmissionColor")
            has_em_col = em_c is not None and (float(em_c.r) > 0.01 or float(em_c.g) > 0.01 or float(em_c.b) > 0.01)

            if img is None:
                if col_c is not None:
                    base_color_factor = [float(col_c.r), float(col_c.g), float(col_c.b), float(col_c.a)]
                if has_em_col:
                    emissive_factor = [float(em_c.r), float(em_c.g), float(em_c.b)]
                if is_special and "wall" in lmname and max(base_color_factor[:3]) < 0.02 and not has_em_col:
                    # Avoid pure pitch-black cavern outer backdrop walls (e.g. g055 M_CB_055_Wall_24)
                    base_color_factor = [0.06, 0.09, 0.16, 1.0]
                if "light" in lmname or (dst_blend > 0.5 and z_write < 0.5) or (not is_special and emissive_factor is not None):
                    alpha_mode = "BLEND"
                    base_color_factor[3] = min(base_color_factor[3], 0.85)
                    unlit = True
                    double_sided = True
                else:
                    alpha_mode = "OPAQUE"
                    base_color_factor[3] = 1.0
            else:
                img_arr = np.array(img, dtype=np.float32)
                min_alpha = int(img_arr[:, :, 3].min())
                is_floor_mat = ("floor" in lmname) or ("ground" in lmname)
                is_light_or_star = ("light" in lmname) or ("star" in lmname)
                is_water_mat = "water" in lmname

                if is_special:
                    # Apply authentic BDSP _Color tint (essential for distinct E4 chambers g038..g041,
                    # Gyms g024..g031, Spear Pillar g036, Battle Tower g046, etc.).
                    if col_c is not None and (float(col_c.r) > 0.02 or float(col_c.g) > 0.02 or float(col_c.b) > 0.02):
                        base_color_factor = [
                            max(0.0, min(1.5, float(col_c.r))),
                            max(0.0, min(1.5, float(col_c.g))),
                            max(0.0, min(1.5, float(col_c.b))),
                            max(0.0, min(1.0, float(col_c.a))),
                        ]
                    elif is_light_or_star and has_em_col:
                        base_color_factor = [
                            max(0.0, min(1.5, float(em_c.r))),
                            max(0.0, min(1.5, float(em_c.g))),
                            max(0.0, min(1.5, float(em_c.b))),
                            1.0,
                        ]

                    if is_floor_mat and min_alpha >= 250:
                        # Solid floor tiles (e.g. Battle Tower g046 Floor_38/39) stay opaque with depth write.
                        alpha_mode = "OPAQUE"
                        alpha_cutoff = None
                        base_color_factor[3] = 1.0
                    elif is_water_mat and dst_blend > 0.5:
                        alpha_mode = "BLEND"
                        double_sided = True
                        base_color_factor = [
                            max(base_color_factor[0], 0.28),
                            max(base_color_factor[1], 0.55),
                            max(base_color_factor[2], 0.72),
                            0.82,
                        ]
                    elif dst_blend > 0.5 and z_write < 0.5:
                        alpha_mode = "BLEND"
                        alpha_cutoff = None
                        double_sided = True
                        if is_light_or_star:
                            unlit = True
                            # Additive spotlight/star textures often store opaque alpha=255 over black RGB:
                            # derive soft alpha from luminance so black borders become transparent!
                            if min_alpha >= 250:
                                lum = np.max(img_arr[:, :, :3], axis=2)
                                img_arr[:, :, 3] = np.clip(lum * 0.80, 0.0, 255.0)
                                img = Image.fromarray(np.clip(img_arr, 0, 255).astype(np.uint8), mode="RGBA")
                    elif alpha_mode == "OPAQUE":
                        base_color_factor[3] = 1.0

                    # Composite _EmissionTex glowing accents onto opaque/masked indoor architecture
                    # (e.g. Cynthia g042 cyan floor runes, Battle Tower g046 wall strips, Gym trim).
                    em_te = tex_envs.get("_EmissionTex")
                    if (
                        alpha_mode != "BLEND"
                        and has_em_col
                        and em_te
                        and em_te.m_Texture.path_id
                        and not use_uv1
                    ):
                        em_img = em_te.m_Texture.read().image.convert("RGBA")
                        if em_img.size != img.size:
                            em_img = em_img.resize(img.size, Image.Resampling.BILINEAR)
                        em_arr = np.array(em_img, dtype=np.float32)[:, :, :3]
                        em_mul = np.array([float(em_c.r), float(em_c.g), float(em_c.b)], dtype=np.float32)
                        img_arr = np.array(img, dtype=np.float32)
                        img_arr[:, :, :3] = np.clip(img_arr[:, :, :3] + em_arr * em_mul[None, None, :] * 0.75, 0.0, 255.0)
                        img = Image.fromarray(img_arr.astype(np.uint8), mode="RGBA")
                elif dst_blend > 0.5 and alpha_mode == "OPAQUE":
                    alpha_mode = "BLEND"
                    double_sided = True
                    if "light" in lmname:
                        unlit = True

        if use_uv1 and uv1 is not None:
            uv_out = uv1.copy()
            uv_out[:, 1] = 1.0 - uv_out[:, 1]
        else:
            uv_out = uv0.copy()
            uv_out[:, 0] = uv_out[:, 0] * usx + uox
            uv_out[:, 1] = 1.0 - (uv_out[:, 1] * usy + uoy)

        tex_idx = None
        if img is not None:
            tex_idx = builder.add_texture_png(img, f"{mname}_diffuse", wrap_s=WRAP_REPEAT, wrap_t=WRAP_REPEAT)
            decoded_textures.append((mname, img))

        gltf_mat_idx = builder.add_material(
            name=mname,
            base_color_tex=tex_idx,
            base_color_factor=base_color_factor,
            alpha_mode=alpha_mode,
            alpha_cutoff=alpha_cutoff,
            double_sided=double_sided,
            emissive_factor=emissive_factor,
            unlit=unlit,
        )

        # P3: Split non-sky arena geometry per material into 16m x 16m spatial cells by triangle centroid X/Z
        # so the renderer's per-submesh AABB frustum & shadow-box culling can reject distant chunks cleanly.
        tris = indices.reshape((-1, 3))
        if "sky" in lmname or len(tris) == 0:
            cell_groups = [tris]
        else:
            cx = (pos[tris[:, 0], 0] + pos[tris[:, 1], 0] + pos[tris[:, 2], 0]) / 3.0
            cz = (pos[tris[:, 0], 2] + pos[tris[:, 1], 2] + pos[tris[:, 2], 2]) / 3.0
            cell_x = np.floor(cx / ARENA_SPATIAL_CELL_SIZE).astype(np.int64)
            cell_z = np.floor(cz / ARENA_SPATIAL_CELL_SIZE).astype(np.int64)
            cell_keys = (cell_x << 32) ^ (cell_z & 0xFFFFFFFF)
            order = np.argsort(cell_keys, kind="stable")
            sorted_keys = cell_keys[order]
            sorted_tris = tris[order]
            _, splits = np.unique(sorted_keys, return_index=True)
            cell_groups = np.split(sorted_tris, splits[1:])

        for cell_tris in cell_groups:
            if len(cell_tris) == 0:
                continue
            uniq, inv = np.unique(cell_tris.ravel(), return_inverse=True)
            c_pos = pos[uniq].astype(np.float32)
            c_norm = norm[uniq].astype(np.float32)
            c_uv = uv_out[uniq].astype(np.float32)
            c_idx = inv.astype(np.uint32)
            total_verts += len(c_pos)

            pos_acc = builder.add_accessor(c_pos, COMP_FLOAT, "VEC3", TARGET_ARRAY_BUFFER, include_minmax=True)
            norm_acc = builder.add_accessor(c_norm, COMP_FLOAT, "VEC3", TARGET_ARRAY_BUFFER)
            uv_acc = builder.add_accessor(c_uv, COMP_FLOAT, "VEC2", TARGET_ARRAY_BUFFER)
            if len(c_pos) < 65535:
                idx_acc = builder.add_accessor(c_idx.astype(np.uint16), COMP_UNSIGNED_SHORT, "SCALAR", TARGET_ELEMENT_ARRAY_BUFFER)
            else:
                idx_acc = builder.add_accessor(c_idx, COMP_UNSIGNED_INT, "SCALAR", TARGET_ELEMENT_ARRAY_BUFFER)

            primitives.append(
                {
                    "attributes": {
                        "POSITION": pos_acc,
                        "NORMAL": norm_acc,
                        "TEXCOORD_0": uv_acc,
                    },
                    "indices": idx_acc,
                    "material": gltf_mat_idx,
                }
            )

    if is_special and ground_id in SPECIAL_SKY_PRESETS:
        hor_rgb, zen_rgb, add_stars = SPECIAL_SKY_PRESETS[ground_id]
        sky_v, sky_t = _append_special_sky_dome(
            builder, primitives, ground_id, hor_rgb, zen_rgb, add_stars=add_stars
        )
        total_verts += sky_v
        total_tris += sky_t

    mesh_idx = len(builder.meshes)
    builder.meshes.append({"name": f"arena_{biome}_{ground_id}", "primitives": primitives})
    node_idx = len(builder.nodes)
    builder.nodes.append({"name": f"arena_{biome}", "mesh": mesh_idx})
    builder.scene_roots.append(node_idx)

    os.makedirs(os.path.dirname(os.path.abspath(out_glb_path)), exist_ok=True)
    tmp_path = f"{out_glb_path}.tmp.{os.getpid()}"
    file_bytes = builder.write(tmp_path)
    os.replace(tmp_path, out_glb_path)

    return {
        "biome": biome,
        "source_ground": ground_id,
        "yaw_deg": yaw_deg,
        "file": os.path.relpath(out_glb_path, os.path.dirname(os.path.dirname(out_glb_path))),
        "size_bytes": file_bytes,
        "source_meshes": mesh_count,
        "primitives": len(primitives),
        "vertices": total_verts,
        "triangles": total_tris,
        "materials": len(builder.materials),
        "textures": len(builder.textures),
        "ground_offset_y": round(-ground_y, 4),
        "bbox_min": [round(float(x), 4) for x in all_min],
        "bbox_max": [round(float(x), 4) for x in all_max],
        "decoded_textures": decoded_textures,
    }


def _normalize_arena_id(token: str) -> str:
    t = token.strip().lower()
    if t in ARENA_BIOME_MAP:
        return t
    if t.startswith("g") and t[1:].isdigit():
        return f"g{int(t[1:]):03d}"
    if t.isdigit():
        return f"g{int(t):03d}"
    return t


def _discover_all_arena_ids(aa_root: str) -> list[str]:
    """Return every battle arena ground bundle ID (g001..g099) present in RomFS, sorted numerically."""
    ground_dir = os.path.join(aa_root, "Environments/bg/arenas/ground")
    if not os.path.isdir(ground_dir):
        raise FileNotFoundError(f"Arena ground directory not found: {ground_dir}")
    found: list[str] = []
    for name in os.listdir(ground_dir):
        if re.fullmatch(r"g0\d\d", name) and os.path.isfile(os.path.join(ground_dir, name)):
            found.append(name)
    found.sort(key=lambda s: int(s[1:]))
    return found


def _is_valid_glb(path: str) -> bool:
    """Quick structural sanity check for an already-extracted .glb file."""
    if not os.path.isfile(path):
        return False
    size = os.path.getsize(path)
    if size <= 1024:
        return False
    try:
        with open(path, "rb") as f:
            hdr = f.read(12)
        if len(hdr) < 12:
            return False
        magic, version, declared_len = struct.unpack("<4sII", hdr)
        return magic == b"glTF" and version == 2 and declared_len == size
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Extract BDSP 3D battle arenas (default 8 biomes, specialized, or all 75/75 g<NNN> arenas) to .glb"
    )
    ap.add_argument(
        "--romfs-cache",
        default=str(Path.home() / "dz-team/bdsp3d-scratch/romfs"),
        help="Path to unpacked BDSP RomFS cache (contains Data/StreamingAssets/AssetAssistant)",
    )
    ap.add_argument(
        "--aa-root",
        default=None,
        help="Direct path to AssetAssistant directory (overrides --romfs-cache)",
    )
    ap.add_argument(
        "--out",
        default=str(Path.home() / "dz-team/bdsp3d-assets/arenas"),
        help="Output directory for extracted .glb files (default: ~/dz-team/bdsp3d-assets/arenas)",
    )
    ap.add_argument(
        "--all-arenas",
        action="store_true",
        help="Batch-extract every BDSP battle arena (all 75/75 g001..g078 bundles) as g<NNN>.glb, skipping valid existing .glb files unless --force is given",
    )
    ap.add_argument(
        "--all-special",
        action="store_true",
        help="Extract all specialized Sinnoh BDSP arenas (8 Gyms, 4 E4 + Cynthia, iconic landmarks) as g<NNN>.glb",
    )
    ap.add_argument(
        "--ids",
        default=None,
        help="Comma-separated arena IDs or biome stems (e.g. g024,g025,g042 or 24,25,42)",
    )
    ap.add_argument(
        "--all-biomes",
        action="store_true",
        help="Extract all 8 default biome arenas (plain_route, forest, ...)",
    )
    ap.add_argument("--yaw", type=float, default=0.0, help="Optional yaw rotation in degrees (default: 0.0)")
    ap.add_argument("--skip-existing", action="store_true", help="Skip already extracted valid .glb files")
    ap.add_argument("--force", action="store_true", help="Re-extract even if a valid .glb already exists (overrides --all-arenas default skip)")
    args = ap.parse_args(argv)

    aa_root = (
        os.path.expanduser(args.aa_root)
        if args.aa_root
        else os.path.join(os.path.expanduser(args.romfs_cache), "Data", "StreamingAssets", "AssetAssistant")
    )
    if not os.path.isdir(aa_root):
        print(f"ERROR: AssetAssistant directory not found: {aa_root}", file=sys.stderr)
        return 1

    out_dir = os.path.expanduser(args.out)
    os.makedirs(out_dir, exist_ok=True)

    targets: list[str] = []
    if args.all_arenas:
        for gid in _discover_all_arena_ids(aa_root):
            if gid not in targets:
                targets.append(gid)
    if args.all_special:
        for gid in SPECIAL_ARENA_IDS:
            if gid not in targets:
                targets.append(gid)
    if args.ids:
        for tok in args.ids.split(","):
            tok = tok.strip()
            if tok:
                norm = _normalize_arena_id(tok)
                if norm not in targets:
                    targets.append(norm)
    if args.all_biomes or not targets:
        for b in ARENA_BIOME_MAP.keys():
            if b not in targets:
                targets.append(b)

    skip_valid = (args.skip_existing or args.all_arenas) and not args.force
    ok_count = 0
    skipped_count = 0
    failed: list[tuple[str, str]] = []
    for target in targets:
        out_glb = os.path.join(out_dir, f"{target}.glb")
        if skip_valid and _is_valid_glb(out_glb):
            print(f"[arena] SKIP {target} (valid glb exists: {os.path.getsize(out_glb) // 1024} KB)")
            ok_count += 1
            skipped_count += 1
            continue
        try:
            info = extract_arena_glb(aa_root, biome=target, out_glb_path=out_glb, yaw_deg=args.yaw)
            print(
                f"[arena] OK {target} ({info['source_ground']}): {info['size_bytes'] // 1024} KB, "
                f"verts={info['vertices']}, tris={info['triangles']}, prims={info['primitives']}, "
                f"mats={info['materials']}, y_off={info['ground_offset_y']}"
            )
            ok_count += 1
        except Exception as exc:
            print(f"[arena] FAIL {target}: {exc}", file=sys.stderr)
            failed.append((target, str(exc)))

    print(
        f"[arena] Done: {ok_count}/{len(targets)} arenas in {out_dir} "
        f"(extracted={ok_count - skipped_count}, skipped={skipped_count}, failed={len(failed)})"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
