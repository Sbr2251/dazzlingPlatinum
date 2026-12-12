"""Offline previews, sampling the final NSBMD geometry and NSBTX with the Gen 5 forest camera."""

import math
import sys
from pathlib import Path

import numpy as np
import terrain as T
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "routes/r206_207"))
import render


def camera(x, z, h, w, height):
    pitch = math.radians(48)
    sn, cs = math.sin(pitch), math.cos(pitch)
    scale = height / 2 / math.tan(math.radians(13.5))

    def project(points):
        dx, dy, dz = (points - [(x + 0.5) * 16, (h + 1) * 16, (z + 0.5) * 16]).T
        depth = 385 - dy * sn - dz * cs
        return w / 2 + dx * scale / depth, height / 2 - (cs * dy - sn * dz) * scale / depth, depth

    return project


def light_shafts(rgb):
    """Sample the port's kind 4 weather pass at time zero for visibility review."""
    intensity = 0.10  # Eterna Forest in src/fx_weather.c
    h, w = rgb.shape[:2]
    v, u = np.mgrid[:h, :w]
    u, v = (u + 0.5) / w, 1 - (v + 0.5) / h
    beams = (0.5 + 0.5 * np.sin((u * 2.2 - v * 1.4) * 9)) ** 2
    t = np.clip((rgb @ [0.299, 0.587, 0.114] - 0.35) / 0.4, 0, 1)
    canopy = 1 - t * t * (3 - 2 * t)
    shaft = beams * (0.4 + 0.6 * v) * (0.65 + 0.35 * canopy)
    lit = rgb + shaft[:, :, None] * (0.6 * intensity) * [1, 0.95, 0.82]
    return np.clip(lit * (1 + np.array([-0.06, 0.03, -0.06]) * intensity * 0.18), 0, 1)


def render_views(models, atlas, path, props):
    path.mkdir(parents=True, exist_ok=True)
    meshes = render.collect(models, render.texture_arrays(atlas), render.DAY, T.CHUNKS)
    folder = Path(__file__).resolve().parents[2] / "res/field/props/models"
    order = (folder / "map_prop_models.order").read_text().split()
    for prop in props:
        data = (folder / order[prop["model"]]).read_bytes()
        for part in render.collect({340: data}, render.texture_arrays(data), render.DAY, T.CHUNKS):
            part[0][:] += np.array(prop["pos"]) / 4096
            meshes.append(part)
    grid = T.layout()
    for name, x, z in [
        ("crossing", 37, 81),
        ("falls", 50, 65),
        ("upper", 46, 40),
        ("pool", 40, 54),
        ("gate", 75, 35),
        ("log", 27, 69),
        ("trail", 33, 64),
        ("river", 52, 68),
        ("stumps", 58, 68),
        ("chateau", 74, 19),
        ("overview", 0, 0),
    ]:
        if name == "overview":
            width, height = 1152, 1152
            project = render.top_projector(0, 0, 12)
            scene = meshes
        else:
            assert grid[x, z][0] in T.PERMS
            width, height = (682, 384) if name == "crossing" else (512, 384)
            project = camera(x, z, grid[x, z][1], width, height)
            scene = []
            for p, uv, sh, tris, tex, flags in meshes:
                sx, sy, _depth = project(p)
                indices = np.asarray(tris, dtype=int)
                keep = (
                    (sx[indices].max(axis=1) >= 0)
                    & (sx[indices].min(axis=1) < width)
                    & (sy[indices].max(axis=1) >= 0)
                    & (sy[indices].min(axis=1) < height)
                )
                if keep.any():
                    scene.append((p, uv, sh, indices[keep].tolist(), tex, flags))
        arr = render.rasterise(scene, project, width, height, render.DAY["sky"])
        if name != "overview":
            arr = light_shafts(arr)
        im = Image.fromarray((arr * 255).astype("uint8"))
        if name != "overview":
            im = im.resize((width * 2, height * 2), Image.Resampling.NEAREST)
        im.save(path / (name + ".png"))
