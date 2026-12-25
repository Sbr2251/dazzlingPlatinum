"""Shared by the Arc One city builders: the original city chunks, adding our own pieces to them, and textures several builders share.

A builder starts from the original Platinum chunk every time, takes away what it replaces, and adds pieces drawn on a kit.Piece (one unit is one
tile, x and z count from the chunk's north-west corner, y 0 is the city's ground, the camera looks north). Texture names start with the city's prefix:
jcn_ Jubilife, cvs_ Canalave, cvn_ Canalave's north harbour, cvp_ what both parts of Canalave share, gnd_ shared ground, flo_ Floaroma, etn_ Eterna;
at most 15 letters.
"""
from __future__ import annotations

import fcntl
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/valley_windworks"))
import kit  # noqa: E402
import mapdata  # noqa: E402
import narc  # noqa: E402
import nsbmd  # noqa: E402
import nsbtx  # noqa: E402

STOCK = "91260044f5"                                  # the original Platinum maps and textures
DATA = "res/field/mapmodels/data/map_data_{}.bin"
SETS = "res/field/mapmodels/texture_sets/map_texture_set_{}.nsbtx"
PREFIXES = ("cvn_", "cvp_", "cvs_", "etn_", "flo_", "gnd_", "jcn_", "ww_")      # the order they stand in, after everything else


@contextmanager
def locked():
    """Builders run side by side: hold this while reading, changing and writing a file others write too."""
    with open("/tmp/cities.assets.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def stock_bytes(path, rev=STOCK):
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"], check=True, capture_output=True).stdout


def _group(name):
    return next((i + 1 for i, p in enumerate(PREFIXES) if name.startswith(p)), 0)


def texture_set(set_id, textures, prefix, retire=(), replace=None, base=None):
    """-> (the shared set's new bytes, material definitions by name, moving pictures).

    Ours (kit.tex pictures whose names start with prefix) replace our earlier ones; the other builders' stay as they are, in a fixed order, so every
    builder's --check keeps passing. retire: names of old additions to drop, once no map uses them. replace: {original name: (texture, palette)} nsbtx
    entries that take an original picture's place (only the ground builder does this). base: the set's bytes as an earlier call left them, for a
    builder that puts in pictures of two prefixes; by default the file."""
    old = nsbtx.parse(base or (ROOT / SETS.format(set_id)).read_bytes())
    mine, defs, moving = kit.pack({}, limit=1 << 20) if not textures else _pack_own(textures)
    new = nsbtx.parse(mine) if textures else {"textures": [], "palettes": []}
    keep = lambda items: [e for e in items if not e["name"].startswith(prefix) and e["name"] not in retire]  # noqa: E731
    texs, pals = keep(old["textures"]) + new["textures"], keep(old["palettes"]) + new["palettes"]
    for name, (t, p) in (replace or {}).items():
        texs = [t if e["name"] == name else e for e in texs]
        pals = [p if e["name"] == p["name"] else e for e in pals]
    texs.sort(key=lambda e: _group(e["name"]))         # stable: only moves whole groups
    pals.sort(key=lambda e: _group(e["name"]))
    names = {p["name"] for p in pals}
    for t in texs:
        if t["name"] not in defs:
            pal = t["name"] if t["name"] in names else next((p for p in sorted(names) if p.startswith(t["name"].split(".")[0][:12])), None)
            if pal:
                defs[t["name"]] = {"name": t["name"], "texture": t["name"], "palette": pal, "size": [t["w"], t["h"]], "repeat": [True, True],
                                   "polygon_attr": {"lights": 1, "cull": "none" if t["c0"] else "back", "fog": True}}
    return nsbtx.build(texs, pals), defs, moving


def _pack_own(textures):
    """kit.pack wants ww_ names; the pictures keep their own."""
    renamed = {f"ww_{i}": t for i, t in enumerate(textures.values())}
    blob, defs, moving = kit.pack(renamed, limit=1 << 20)
    back = dict(zip(renamed, textures))
    parsed = nsbtx.parse(blob)
    assert all(len(n) <= 15 for n in textures), [n for n in textures if len(n) > 15]
    for e in (*parsed["textures"], *parsed["palettes"]):
        e["name"] = back[e["name"]]
    out, films = {}, {}
    for short, d in defs.items():
        n = back[short]
        out[n] = {**d, "name": n, "texture": n, "palette": n}
    for short, (order, ticks, film) in moving.items():
        frames = nsbtx.parse(film)["textures"]
        for i, f in enumerate(frames):
            f["name"] = f"{back[short]}.{i}"
        films[back[short]] = order, ticks, nsbtx.build(frames, [])
    return nsbtx.build(parsed["textures"], parsed["palettes"]), out, films


def moving_pictures(moving, prefix, base=None):
    """The archive every field map's moving textures live in, with ours in it (names starting with prefix). Everyone else's stay where they are.
    base: the archive as an earlier call left it (bytes)."""
    with tempfile.NamedTemporaryFile() as f:
        f.write(base or kit.ANIMATIONS.read_bytes())
        f.flush()
        header, btnf, files = narc.read_files(f.name)
    table, entries, members = files[0], [], []
    later = tuple(p.encode() for p in PREFIXES if p > prefix) + (b"oc_", b"ef_")
    for i, member in enumerate(files[1:]):
        e = table[4 + i * 52:4 + (i + 1) * 52]
        if not e.startswith(prefix.encode()):
            entries.append(e)
            members.append(member)
    at = next((i for i, e in enumerate(entries) if e.startswith(later)), len(entries))
    for name in sorted(moving, reverse=True):
        order, ticks, blob = moving[name]
        entries.insert(at, name.encode().ljust(16, b"\0") + b"".join(bytes((k, ticks - 1)) for k in order).ljust(36, b"\xff"))
        members.insert(at, blob)
    return narc.build(header, btnf, [len(entries).to_bytes(4, "little") + b"".join(entries), *members])


class Chunk:
    """An original map chunk being changed. meshes: [{material, positions, uvs, normals or colors, tris, quads}] in tiles from its corner."""

    def __init__(self, map_id, rev=STOCK):
        self.id = map_id
        self.sections = mapdata.unpack(stock_bytes(DATA.format(map_id), rev))
        mesh = nsbmd.model_to_mesh(nsbmd.parse_bmd(self.sections["model"])["models"][0], (0, 0))
        self.materials = {m["name"]: m for m in mesh["materials"]}
        self.meshes = mesh["meshes"]
        self.permissions = mapdata.read_permissions(self.sections["permissions"])
        self.props = mapdata.read_props(self.sections["props"])

    def drop(self, gone):
        """Takes away original faces. gone(material, (x, y, z) of the face's middle, its corners) says which."""
        n = 0
        for me in self.meshes:
            for kind in ("tris", "quads"):
                keep = []
                for f in me.get(kind, []):
                    c = [me["positions"][i] for i in f]
                    if gone(me["material"], [sum(p[k] for p in c) / len(c) for k in range(3)], c):
                        n += 1
                    else:
                        keep.append(f)
                me[kind] = keep
        return n

    def add(self, piece):
        """Adds what a kit.Piece drew."""
        for me in piece.meshes():
            self.materials[me["material"]] = piece.material(me["material"])
            self.meshes.append(me)

    def pack(self, bdhc=None):
        """The finished chunk file. Collision stays the original's unless you changed self.permissions or pass plates (bdhc bytes)."""
        meshes = [me for me in self.meshes if me.get("tris") or me.get("quads")]
        used = {me["material"] for me in meshes}
        model = None
        for scale in (0x40000, 0x80000, 0x100000):     # the model format's coordinates reach further with a bigger scale, but get coarser
            try:
                model = nsbmd.mesh_to_model({"name": f"map_data_{self.id}", "materials": [m for n, m in self.materials.items() if n in used], "meshes": meshes}, (0, 0), pos_scale=scale)
                break
            except AssertionError as e:
                if "fx16" not in str(e):
                    raise
        bmd = nsbmd.build_bmd([model])
        assert len(bmd) <= 0x60000, f"MAP_{self.id}: model is {len(bmd)} bytes"
        return mapdata.pack(mapdata.write_permissions(self.permissions), mapdata.write_props(self.props), bmd, bdhc or self.sections["bdhc"])


def write_or_check(out, check):
    """out: {path: bytes}. Writes the files, or with check says which shipped files don't match this source."""
    stale = [p.name for p, d in out.items() if not p.exists() or p.read_bytes() != d]
    if check:
        assert not stale, f"out of date: {stale}"
        print("shipped files match the source")
    else:
        for p, d in out.items():
            p.write_bytes(d)
        print("wrote", ", ".join(p.name for p in out))
