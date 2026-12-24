#!/usr/bin/env python3
"""Append what Route 202 v3 needs to area texture set 006 (append only; every existing entry stays byte for byte).

  vb_falls, vb_foam, vb_eddy   the project's own Verity Bluffs water, copied from set 083. fldtanime animates textures by name,
                               so the falls, spray and rings move here with no new animation entry.
  r202_sakura                  Platinum's own round tree (tree01) in blossom. It is a copy, not just a palette, because the HD texture
                               pack matches on texels and would otherwise paint the green tree over it.
  r202_shade                   the stock lawn in shadow, for the ground beside rocks, cliffs and steps.
  r202_falls                   a palette that brings the Verity falls into this brook's deeper blue.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/coronet_lava"), str(ROOT / "tools/lake_verity")]
import nsbtx  # noqa: E402

BASE_REV = "fa9f46eed97aa6a74b046d6573f7038faadeac51"
SETS = "res/field/mapmodels/texture_sets/map_texture_set_{}.nsbtx"
WATER = ("vb_falls", "vb_foam", "vb_eddy")
SAKURA = {3: (255, 222, 230), 4: (250, 197, 213), 6: (246, 172, 197), 7: (213, 164, 180), 8: (230, 148, 180), 9: (213, 123, 164),
          10: (172, 90, 131), 11: (139, 65, 106), 13: (98, 41, 74), 14: (98, 41, 74), 15: (98, 41, 74)}
VRAM_LIMIT = 160 * 1024          # the route playbook's target for the native port


def git(rel):
    return subprocess.check_output(["git", "show", f"{BASE_REV}:{rel}"], cwd=ROOT)


def build() -> bytes:
    base = git(SETS.format("006"))
    s, src = nsbtx.parse(base), nsbtx.parse(git(SETS.format("083")))
    names = {e["name"] for e in s["textures"] + s["palettes"]}
    T, P = ({e["name"]: e for e in src[k]} for k in ("textures", "palettes"))
    tex = [dict(T[n]) for n in WATER]
    pal = [dict(P[n]) for n in WATER]
    tree = next(p for p in s["palettes"] if p["name"] == "tree01")
    cols = list(tree["colors"][:16])
    for i, c in SAKURA.items():
        cols[i] = nsbtx.bgr555(c)
    pal.append(dict(name="r202_sakura", colors=cols, pltt4=0))
    # 13, 14 and 15 are the same colour, so renaming 13 to 15 changes the texels and nothing you can see.
    atlas = dict(next(t for t in s["textures"] if t["name"] == "tree01"), name="r202_sakura")
    swap = {13: 15, 15: 13}
    atlas["data"] = bytes(swap.get(b & 15, b & 15) | swap.get(b >> 4, b >> 4) << 4 for b in atlas["data"])
    tex.append(atlas)
    lawn = dict(next(t for t in s["textures"] if t["name"] == "ngrass"), name="r202_shade")
    lawn["data"] = bytes((b & 15) + 8 | (b >> 4) + 8 << 4 for b in lawn["data"])
    tex.append(lawn)
    green = [nsbtx.rgb(c) for c in next(p for p in s["palettes"] if p["name"] == "grass")["colors"][:8]]
    dark = [nsbtx.bgr555((round(r * .66), round(g * .74), round(b * .82))) for r, g, b in green]
    pal.append(dict(name="r202_shade", colors=[0] * 8 + dark, pltt4=0))
    for name in ("vb_falls", "vb_foam", "vb_eddy"):
        cs = [nsbtx.rgb(c) for c in P[name]["colors"][:16]]
        lum = [(.3 * r + .59 * g + .11 * b) / 255 for r, g, b in cs]
        deep, mid, high = (57, 131, 189), (139, 205, 238), (246, 255, 255)
        out_c = []
        for v in lum:
            t = min(1.0, max(0.0, (v - .55) / .43))
            a, b, f = (deep, mid, t * 2) if t < .5 else (mid, high, t * 2 - 1)
            out_c.append(nsbtx.bgr555(tuple(round(a[k] + (b[k] - a[k]) * f) for k in range(3))))
        pal.append(dict(name=name.replace("vb_", "r202_"), colors=out_c, pltt4=0))
    assert not {t["name"] for t in s["textures"]} & {e["name"] for e in tex}
    for e in s["textures"] + s["palettes"] + tex + pal:
        e.pop("off", None)
    out = nsbtx.build(s["textures"] + tex, s["palettes"] + pal, pal_flag=s["header"]["pal_flag"])
    a, b = nsbtx.parse(base), nsbtx.parse(out)
    BT, BP = {t["name"]: t for t in b["textures"]}, {p["name"]: p for p in b["palettes"]}
    for t in a["textures"]:
        assert all(BT[t["name"]][k] == t[k] for k in ("data", "fmt", "w", "h", "c0")), t["name"]
    for p in a["palettes"]:
        assert BP[p["name"]]["data"].startswith(p["data"]), p["name"]
    used = sum(nsbtx.vram_usage(b))
    assert used <= VRAM_LIMIT, used
    print(f"set 006: +{len(tex)} textures, +{len(pal)} palettes, VRAM {sum(nsbtx.vram_usage(a))} -> {used} B, existing entries unchanged")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = build()
    if not args.dry_run:
        (ROOT / SETS.format("006")).write_bytes(data)
