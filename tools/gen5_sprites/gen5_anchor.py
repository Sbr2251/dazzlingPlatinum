#!/usr/bin/env python3
"""Black/White 2's sprite anchor (the MultiCellSprite origin) in each Gen 5 stream canvas.

Black 2 draws a battle sprite (MultiCellSpriteSystem_Draw, pokebw2 src/pml/pml_multi_cell_sprite.c)
with its origin at the battler's position (DEFAULT_POSITION_SINGLE / DOUBLE): the multi-cell's
nodes and cells are laid out about that origin, so where the art sits relative to the pad (a
flier hovering, a sprite drawn off centre) is part of the sprite data. The streams
(gen5_stream.py) keep only the art: their frames are the PokeAPI GIFs' union box, centred and
standing on the canvas's ground row. This tool finds, for each species and face, where Black 2's
origin falls in the stream canvas:

  1. render the first frame of the battle idle animation from the pokebw2 decomp's
     {face}_multi_cells.nmcr / _animations.nanr / _info.bin (gen5_mcss.py, origin known);
  2. decode the stream's first frame (res/prebuilt/battle/graphic/mon_stream.narc);
  3. register the two opaque masks (a translation; scored by the masks' agreement);
  4. the origin in the canvas is the MCSS origin moved by that translation.

A face whose registration doesn't agree well enough (different art, a resized stream) gets no
anchor and keeps the stream's own placement (feet on the union bottom, centre column).
Writes include/battle/battle_gen5_mcss_anchor.h (generated; static_checks does not rebuild it).

    python3 tools/gen5_sprites/gen5_anchor.py [--bw2 DIR] [-j N] [--only chimchar,starly]
"""
import argparse
import os
import struct
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "battle_stage"))

import gen5_mcss as M  # noqa: E402
from nitro import lz77_decompress, read_narc  # noqa: E402

NARC = os.path.join(ROOT, "res/prebuilt/battle/graphic/mon_stream.narc")
OUT = os.path.join(ROOT, "include/battle/battle_gen5_mcss_anchor.h")
BW2_DIR = os.environ.get("GEN5_BW2_DIR", os.path.expanduser("~/dz-team.noindex/gen5-ref/pokebw2"))
CANVAS_W, CANVAS_H = 128, 96
POKEGRA_FILES = 6
FACES = (("back", 1), ("front", 3))  # male files; a female member uses the same anchor
MIN_SCORE = 0.85  # mask agreement (intersection over union) a registration needs
NONE = 0x7FFF


def species_list():
    with open(os.path.join(ROOT, "generated/species.txt")) as f:
        return [line.strip()[len("SPECIES_"):].lower() for line in f if line.strip()]


def stream_first_frame(member):
    """The stream's first shown frame as a CANVAS_H x CANVAS_W index array."""
    nf, _scale, ns, left, width, top, height = struct.unpack_from("<BBHBBBB", member)
    offsets = struct.unpack_from(f"<{nf}I", member, 8)
    steps = member[8 + 4 * nf:8 + 4 * nf + 2 * ns]
    first = steps[0] if ns else 0
    raw = lz77_decompress(member[offsets[first]:])
    canvas = np.zeros((CANVAS_H, CANVAS_W), dtype=np.uint8)
    w = width
    for row in range(height):
        line = raw[row * w:(row + 1) * w]
        for b, byte in enumerate(line):
            x = (left + b) * 2
            canvas[top + row, x] = byte & 0xF
            canvas[top + row, x + 1] = byte >> 4
    return canvas


def mcss_first_frame(sprite):
    """The first frame of the battle idle (multi-cell animation sequence 0), on gen5_mcss's
    render canvas (origin at ORIGIN_X, ORIGIN_Y)."""
    seq = sprite.mc_anims[0]
    mc_player = M.Player(seq)
    anims = {}
    content = mc_player.content()
    for node in sprite.multi_cells[content[0]]["nodes"]:
        anims[node[3]] = M.Player(sprite.cell_anims[node[0]])
    cells = [(node, anims[node[3]].content()) for node in sprite.multi_cells[content[0]]["nodes"]]
    return M.render_frame(sprite, content, cells)


def register(a, b):
    """(du, dv, score): b[y + dv, x + du] ~ a[y, x] for the opaque masks; the bounding boxes'
    bottom centres give the first guess, refined over +-6 px."""
    ma, mb = a != 0, b != 0
    pa, pb = np.argwhere(ma), np.argwhere(mb)
    if len(pa) == 0 or len(pb) == 0:
        return 0, 0, 0.0
    ga = ((pa[:, 1].min() + pa[:, 1].max()) / 2, pa[:, 0].max())
    gb = ((pb[:, 1].min() + pb[:, 1].max()) / 2, pb[:, 0].max())
    du0, dv0 = int(round(gb[0] - ga[0])), int(gb[1] - ga[1])
    best = (0.0, du0, dv0)
    ys, xs = pa[:, 0], pa[:, 1]
    nb = len(pb)
    for dv in range(dv0 - 6, dv0 + 7):
        for du in range(du0 - 6, du0 + 7):
            y, x = ys + dv, xs + du
            ok = (y >= 0) & (y < CANVAS_H) & (x >= 0) & (x < CANVAS_W)
            inter = int(mb[y[ok], x[ok]].sum())
            union = len(pa) + nb - inter
            s = inter / union if union else 0.0
            if s > best[0]:
                best = (s, du, dv)
    return best[1], best[2], best[0]


def anchor_of(job):
    name, face, member = job
    sdir = os.path.join(BW2_DIR, "res/pokemon", name)
    if not os.path.exists(os.path.join(sdir, f"{face}_multi_cells.nmcr")):
        return name, face, None, 0.0
    try:
        sprite = M.Sprite(sdir, face)
        a = mcss_first_frame(sprite)
        b = stream_first_frame(member)
    except Exception as e:  # a sprite the renderer can't read keeps the stream's placement
        print(f"{name} {face}: {e}", file=sys.stderr)
        return name, face, None, 0.0
    du, dv, score = register(a, b)
    if score < MIN_SCORE:
        return name, face, None, score
    return name, face, (M.ORIGIN_X + du, M.ORIGIN_Y + dv), score


def main():
    global BW2_DIR
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bw2", default=BW2_DIR)
    ap.add_argument("-j", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--only", help="comma list of species names (prints, writes nothing)")
    args = ap.parse_args()
    BW2_DIR = args.bw2
    narc = read_narc(NARC)
    _ver, npg, _nop, _ = struct.unpack_from("<4H", narc[0])
    pokegra = struct.unpack_from(f"<{npg}H", narc[0], 8)
    species = species_list()
    names = args.only.split(",") if args.only else species
    jobs = []
    for name in names:
        sid = species.index(name)
        for face, fi in FACES:
            k = sid * POKEGRA_FILES + fi
            if k < len(pokegra) and pokegra[k]:
                jobs.append((name, face, narc[pokegra[k]]))
    with Pool(args.j) as pool:
        results = pool.map(anchor_of, jobs, chunksize=4)
    table = {}
    low = []
    for name, face, anchor, score in results:
        if anchor is None:
            if score > 0:
                low.append((name, face, round(score, 2)))
            continue
        table[name, face] = anchor
        if args.only:
            print(f"{name} {face}: origin u {anchor[0]} v {anchor[1]} (agreement {score:.2f})")
    if args.only:
        for n in low:
            print("no anchor (low agreement):", n)
        return
    lines = [
        "// Generated by tools/gen5_sprites/gen5_anchor.py: do not edit.",
        "// Black/White 2's sprite origin (the MultiCellSprite position, pokebw2",
        "// MultiCellSpriteSystem_Draw) in each species' Gen 5 stream canvas (128 x 96 texels), per",
        "// face: { back u, back v, front u, front v }. GEN5_MCSS_ANCHOR_NONE: no Black 2 data or the",
        "// art didn't register; the stream's own placement (centre column, feet on the ground row)",
        "// stays. v may lie below the canvas (a flier's origin is under its art).",
        "#ifndef POKEPLATINUM_BATTLE_GEN5_MCSS_ANCHOR_H",
        "#define POKEPLATINUM_BATTLE_GEN5_MCSS_ANCHOR_H",
        "",
        f"#define GEN5_MCSS_ANCHOR_NONE {NONE}",
        f"#define GEN5_MCSS_ANCHOR_COUNT {len(species)}",
        "",
        "static const short sGen5McssAnchor[GEN5_MCSS_ANCHOR_COUNT][4] = {",
    ]
    for sid, name in enumerate(species):
        vals = []
        for face, _ in FACES:
            a = table.get((name, face))
            vals += [a[0], a[1]] if a else [NONE, NONE]
        lines.append(f"    {{ {vals[0]}, {vals[1]}, {vals[2]}, {vals[3]} }}, // {name}")
    lines += ["};", "", "#endif // POKEPLATINUM_BATTLE_GEN5_MCSS_ANCHOR_H", ""]
    with open(OUT, "w") as f:
        f.write("\n".join(lines))
    print(f"{len(table)} faces anchored of {len(jobs)}; {len(low)} below agreement {MIN_SCORE}: {low[:20]}")


if __name__ == "__main__":
    main()
