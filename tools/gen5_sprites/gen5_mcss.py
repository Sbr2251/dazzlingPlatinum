#!/usr/bin/env python3
"""Renders a Black/White 2 battle sprite (MultiCellSprite, "MCSS") to indexed frames, offline.

A B/W battle sprite is a puppet: parts of one 256x128 image (front.png / back.png) drawn as quads,
each moved by its own cell animation (docs/cells-and-animations.md in the pokebw2 decomp):

    *_multi_animations.nmar   which multi-cell to show and for how long (sequence 0: the battle idle)
    *_multi_cells.nmcr        a multi-cell: nodes, each a cell animation sequence at a position
    *_animations.nanr.lz11    a cell animation: frames of a cell index, with scale, rotation, translation
    *_info.bin                per cell: the quad(s) of the image it draws

This mirrors MultiCellSpriteSystem_Draw / MultiCellSprite_DrawQuad (pokebw2
src/pml/pml_multi_cell_sprite.c) and NitroSystem's multi-cell animation ticking, at the game's
60 frames a second, and samples each quad nearest-neighbour as the DS's 3D engine does. gen5_stream.py
uses it for the species whose battle sprites come from PL_OTHERPOKE (the forms), which PokeAPI's
GIFs don't cover. Needs numpy and PIL.

    gen5_mcss.py DIR [--face front|back] [--out sheet.png]   render one sprite dir as a contact sheet
"""

import argparse
import math
import os
import struct

import numpy as np
from PIL import Image

TEX_W, TEX_H = 256, 128
CANVAS_W, CANVAS_H = 320, 256  # big enough for any part's motion
ORIGIN_X, ORIGIN_Y = 160, 200  # the sprite's origin (its ground point) on the render canvas

ELEMENT_INDEX, ELEMENT_SRT, ELEMENT_T = 0, 1, 2
PLAY_FORWARD, PLAY_FORWARD_LOOP, PLAY_REVERSE, PLAY_REVERSE_LOOP = 1, 2, 3, 4
NODE_RESET, NODE_CONTINUE = 0, 1


# ---------------------------------------------------------------------------------------------
# Files

def lz11_decompress(data):
    """LZ77 type 0x11 (the *.lz11 files); other data is returned unchanged."""
    if not data or data[0] != 0x11:
        return bytes(data)
    size = data[1] | (data[2] << 8) | (data[3] << 16)
    src = 4
    if size == 0:
        size = struct.unpack_from("<I", data, 4)[0]
        src = 8
    out = bytearray()
    while len(out) < size:
        flags = data[src]
        src += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if not flags & (0x80 >> bit):
                out.append(data[src])
                src += 1
                continue
            b0 = data[src]
            ind = b0 >> 4
            if ind == 0:
                length = (((b0 & 0xF) << 4) | (data[src + 1] >> 4)) + 0x11
                disp = (((data[src + 1] & 0xF) << 8) | data[src + 2]) + 1
                src += 3
            elif ind == 1:
                length = (((b0 & 0xF) << 12) | (data[src + 1] << 4) | (data[src + 2] >> 4)) + 0x111
                disp = (((data[src + 2] & 0xF) << 8) | data[src + 3]) + 1
                src += 4
            else:
                length = ind + 1
                disp = (((b0 & 0xF) << 8) | data[src + 1]) + 1
                src += 2
            for _ in range(length):
                out.append(out[-disp])
    return bytes(out[:size])


def blocks(data):
    """{magic: block data} of a Nitro file (magics as stored, e.g. b"KNBA")."""
    header_size, count = struct.unpack_from("<HH", data, 12)
    pos, out = header_size, {}
    for _ in range(count):
        magic, size = data[pos:pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        out[magic] = data[pos + 8:pos + size]
        pos += size
    return out


def read_animations(data):
    """NANR / NMAR: [{"element", "play_mode", "loop_start", "frames": [(duration, content)]}],
    content (index, rotation, sx, sy, px, py) with the scale in 4096ths, rotation in 65536ths."""
    d = blocks(data)[b"KNBA"]
    count, _, seq_at, frame_at, data_at = struct.unpack_from("<HHIII", d, 0)
    sequences = []
    for i in range(count):
        n, loop_start, anim_type, play_mode, frames_off = struct.unpack_from("<HHIII", d, seq_at + 16 * i)
        element = anim_type & 0xFFFF
        frames = []
        for k in range(n):
            off, duration = struct.unpack_from("<IH", d, frame_at + frames_off + 8 * k)
            p = data_at + off
            if element == ELEMENT_INDEX:
                content = (struct.unpack_from("<H", d, p)[0], 0, 4096, 4096, 0, 0)
            elif element == ELEMENT_SRT:
                index, rot, sx, sy, px, py = struct.unpack_from("<HHiihh", d, p)
                content = (index, rot, sx, sy, px, py)
            elif element == ELEMENT_T:
                index, _, px, py = struct.unpack_from("<HHhh", d, p)
                content = (index, 0, 4096, 4096, px, py)
            else:
                raise ValueError(f"animation element type {element}")
            frames.append((duration, content))
        sequences.append({"element": element, "play_mode": play_mode, "loop_start": loop_start, "frames": frames})
    return sequences


def read_multi_cells(data):
    """NMCR: [{"cell_animations", "nodes": [(sequence, x, y, cell_animation, play_mode)]}]"""
    d = blocks(data)[b"KBCM"]
    count, _, mc_at, hier_at = struct.unpack_from("<HHII", d, 0)
    out = []
    for i in range(count):
        n_nodes, n_anims, nodes_off = struct.unpack_from("<HHI", d, mc_at + 8 * i)
        nodes = []
        for k in range(n_nodes):
            seq, x, y, attr = struct.unpack_from("<HhhH", d, hier_at + nodes_off + 8 * k)
            nodes.append((seq, x, y, attr >> 8, attr & 0xF))
        out.append({"cell_animations": n_anims, "nodes": nodes})
    return out


def read_info(data):
    """*_info.bin (MCSSBin): the size and offset of the sprite, and per cell its quads
    [(x, y, width, height, s, t)] (x, y in 256ths of a pixel, the rest in 4096ths), quad2 first."""
    count, width, height, offset_x, offset_y = struct.unpack_from("<IHHhh", data, 0)
    cells = []
    for i in range(count):
        v = struct.unpack_from("<12i", data, 12 + 48 * i)
        quads = []
        if any(v[6:]) and v[8] != 0:
            quads.append(v[6:])
        quads.append(v[:6])
        cells.append(quads)
    return {"width": width, "height": height, "offset_x": offset_x, "offset_y": offset_y, "cells": cells}


def read_pal(path):
    """JASC-PAL -> [(r, g, b)] * 16"""
    with open(path) as f:
        lines = f.read().split()
    n = int(lines[2])
    return [tuple(int(x) for x in lines[3 + 3 * i:6 + 3 * i]) for i in range(n)]


def read_image(path):
    """The 256x128 image as palette indices."""
    im = Image.open(path)
    if im.mode != "P":
        raise ValueError(f"{path}: not an indexed PNG")
    px = np.array(im, dtype=np.uint8)
    if px.shape != (TEX_H, TEX_W):
        raise ValueError(f"{path}: {px.shape[1]}x{px.shape[0]}, not {TEX_W}x{TEX_H}")
    return px


class Sprite:
    def __init__(self, sprite_dir, face, image_dir=None):
        """sprite_dir holds {face}_info.bin and the animation files; image_dir (default sprite_dir)
        the image (a form may have only its palettes and share the base form's image)."""
        def path(name):
            return os.path.join(sprite_dir, f"{face}_{name}")

        with open(path("info.bin"), "rb") as f:
            self.info = read_info(f.read())
        with open(path("multi_cells.nmcr"), "rb") as f:
            self.multi_cells = read_multi_cells(f.read())
        with open(path("multi_animations.nmar"), "rb") as f:
            self.mc_anims = read_animations(f.read())
        with open(path("animations.nanr.lz11"), "rb") as f:
            self.cell_anims = read_animations(lz11_decompress(f.read()))
        self.image = read_image(os.path.join(image_dir or sprite_dir, f"{face}.png"))


# ---------------------------------------------------------------------------------------------
# Animation

class Player:
    """NitroSystem's animation controller over one sequence, ticked one frame at a time."""

    def __init__(self, seq):
        self.seq = seq
        self.frame = 0
        self.time = 0
        self.dir = 1
        self.done = False

    def content(self):
        return self.seq["frames"][self.frame][1]

    def tick(self):
        """Returns True when the frame changed."""
        frames = self.seq["frames"]
        if self.done or len(frames) == 0:
            return False
        self.time += 1
        changed = False
        while not self.done and self.time >= max(1, frames[self.frame][0]):
            self.time -= max(1, frames[self.frame][0])
            changed = True
            mode = self.seq["play_mode"]
            nxt = self.frame + self.dir
            if mode in (PLAY_FORWARD, PLAY_FORWARD_LOOP):
                if nxt >= len(frames):
                    if mode == PLAY_FORWARD:
                        self.done = True
                        break
                    nxt = min(self.seq["loop_start"], len(frames) - 1)
            else:  # reverse modes play forward, then back
                if nxt >= len(frames):
                    self.dir = -1
                    nxt = max(0, len(frames) - 2)
                elif nxt < self.seq["loop_start"] or nxt < 0:
                    if mode == PLAY_REVERSE:
                        self.done = True
                        break
                    self.dir = 1
                    nxt = min(self.seq["loop_start"] + 1, len(frames) - 1)
            self.frame = nxt
        return changed


def affine(rot, sx, sy, tx, ty):
    """Column-vector 3x3 of T(tx, ty) * Rz(-rot) * S(sx, sy) in y-up pixels (G3_RotZ(-sin, cos))."""
    a = -rot * 2 * math.pi / 65536
    c, s = math.cos(a), math.sin(a)
    return np.array([[c * sx, -s * sy, tx], [s * sx, c * sy, ty], [0, 0, 1]], dtype=np.float64)


def render_frame(sprite, mc_content, cells):
    """One frame: mc_content the multi-cell animation's content, cells the (node, cell content)
    pairs of the shown multi-cell, node 0 first. Returns CANVAS_H x CANVAS_W indices."""
    canvas = np.zeros((CANVAS_H, CANVAS_W), dtype=np.uint8)
    index, rot, sx, sy, px, py = mc_content
    mc = affine(rot, sx / 4096, sy / 4096, px, -py)
    ys, xs = np.mgrid[0:CANVAS_H, 0:CANVAS_W]
    # Pixel centres in y-up pixels about the origin
    P = np.stack([xs + 0.5 - ORIGIN_X, -(ys + 0.5 - ORIGIN_Y), np.ones_like(xs, dtype=np.float64)]).reshape(3, -1)
    # Node 0 is drawn nearest the camera: paint back to front
    for node, content in reversed(cells):
        cindex, crot, csx, csy, cpx, cpy = content
        _, nx, ny, _, _ = node
        m = mc @ affine(crot, csx / 4096, csy / 4096, cpx + nx, -(cpy + ny))
        if abs(np.linalg.det(m[:2, :2])) < 1e-9:
            continue
        inv = np.linalg.inv(m)
        L = inv @ P
        # quad2 is drawn before quad, nearer the camera: paint quad first
        for qx, qy, qw, qh, qs, qt in reversed(sprite.info["cells"][cindex]):
            w, h = qw / 4096, qh / 4096
            if w == 0 or h == 0:
                continue
            a = (L[0] - qx / 256) / w
            b = (qy / 256 - L[1]) / h
            inside = (a >= 0) & (a < 1) & (b >= 0) & (b < 1)
            if not inside.any():
                continue
            u = np.floor(qs / 4096 + a[inside] * w).astype(np.int64)
            v = np.floor(qt / 4096 + b[inside] * h).astype(np.int64)
            ok = (u >= 0) & (u < TEX_W) & (v >= 0) & (v < TEX_H)
            idx = np.flatnonzero(inside)[ok]
            texel = sprite.image[v[ok], u[ok]]
            opaque = texel != 0
            flat = canvas.reshape(-1)
            flat[idx[opaque]] = texel[opaque]
    return canvas


def render(sprite, sequence=0):
    """One loop of the multi-cell animation sequence: [(CANVAS_H x CANVAS_W indices, duration in
    60 Hz frames)], consecutive equal frames merged."""
    seq = sprite.mc_anims[sequence]
    total = sum(max(1, d) for d, _ in seq["frames"])
    if seq["play_mode"] in (PLAY_REVERSE, PLAY_REVERSE_LOOP):
        total += sum(max(1, d) for d, _ in seq["frames"][1:-1])
    mc_player = Player(seq)
    anims = {}  # cell animation slot -> Player

    def show(mc_index):
        for node in sprite.multi_cells[mc_index]["nodes"]:
            seq_i, _, _, slot, mode = node
            cur = anims.get(slot)
            if mode == NODE_RESET or cur is None or cur.seq is not sprite.cell_anims[seq_i]:
                anims[slot] = Player(sprite.cell_anims[seq_i])

    shown = mc_player.content()[0]
    show(shown)
    out = []
    for t in range(total):
        content = mc_player.content()
        nodes = sprite.multi_cells[content[0]]["nodes"]
        cells = [(node, anims[node[3]].content()) for node in nodes]
        frame = render_frame(sprite, content, cells)
        if out and np.array_equal(out[-1][0], frame):
            out[-1][1] += 1
        else:
            out.append([frame, 1])
        # NNS_G2dTickMCAnimation: the multi-cell animation, then the cell animations it runs
        if mc_player.tick():
            shown = mc_player.content()[0]
            show(shown)
        else:
            for slot in {node[3] for node in sprite.multi_cells[shown]["nodes"]}:
                anims[slot].tick()
    return [(f, d) for f, d in out]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--face", default="front")
    ap.add_argument("--image-dir")
    ap.add_argument("--pal")
    ap.add_argument("--out", default="/tmp/mcss_sheet.png")
    args = ap.parse_args()
    sprite = Sprite(args.dir, args.face, args.image_dir)
    frames = render(sprite)
    pal = read_pal(args.pal or os.path.join(args.image_dir or args.dir, "normal.pal"))
    boxes = [np.argwhere(f != 0) for f, _ in frames]
    lo = np.min([b.min(0) for b in boxes if len(b)], axis=0)
    hi = np.max([b.max(0) for b in boxes if len(b)], axis=0) + 1
    tiles = [f[lo[0]:hi[0], lo[1]:hi[1]] for f, _ in frames]
    cols = min(10, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    th, tw = tiles[0].shape
    sheet = np.zeros((rows * th, cols * tw), dtype=np.uint8)
    for i, t in enumerate(tiles):
        sheet[(i // cols) * th:(i // cols + 1) * th, (i % cols) * tw:(i % cols + 1) * tw] = t
    im = Image.fromarray(sheet, "P")
    im.putpalette([c for rgb in pal for c in rgb] + [0] * (768 - 3 * len(pal)))
    im.save(args.out)
    print(f"{len(frames)} frames, loop {sum(d for _, d in frames)} ticks, union {hi[1] - lo[1]}x{hi[0] - lo[0]}, "
          f"bottom {ORIGIN_Y - hi[0]} px above the origin -> {args.out}")


if __name__ == "__main__":
    main()
