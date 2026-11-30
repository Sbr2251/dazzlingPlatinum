#!/usr/bin/env python3
"""Stdlib-only Nintendo DS 2D graphics helpers for the Gen 5 asset extractor.

- Indexed PNG reading (4/8-bit palette PNGs as the decomp stores them; index 0 is transparent).
- JASC palette reading.
- NNS G2D binary blocks: NANR/NMAR (KNBA), NMCR (KBCM), plus BW2's MCSS "bin" (mcss.bin).
- Two composers, each matching how the original game draws:
  * Platinum cell animations (front_cell.json NCER + front_anim.json NANR, read as JSON from res/trainers/classes),
    which draw each 80x80 frame of front.png through the cell's OAMs (VRAM-transfer cells: cell i draws the frame
    that its transferData entry points at, 3200 bytes = one 80x80 4bpp frame).
  * BW2 multi-cell sprites (MCSS: pokebw2 src/pml/pml_multi_cell_sprite.c), from the decomp's extracted
    res/trainers/sprites/{front,back}/<name>/ files.
"""
import json
import math
import os
import struct
import zlib

# ---------------------------------------------------------------------------------------------------------------
# PNG


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw, h, stride, bpp):
    recon = bytearray(h * stride)
    for y in range(h):
        ftype = raw[y * (stride + 1)]
        row_in = raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)]
        ro = y * stride
        po = (y - 1) * stride
        for x in range(stride):
            v = row_in[x]
            a = recon[ro + x - bpp] if x >= bpp else 0
            b = recon[po + x] if y > 0 else 0
            c = recon[po + x - bpp] if (y > 0 and x >= bpp) else 0
            if ftype == 1:
                v = (v + a) & 0xFF
            elif ftype == 2:
                v = (v + b) & 0xFF
            elif ftype == 3:
                v = (v + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                v = (v + _paeth(a, b, c)) & 0xFF
            recon[ro + x] = v
    return recon


class IndexedImage:
    """w x h palette indices (row-major list) and an RGB palette (list of (r, g, b))."""

    def __init__(self, w, h, pix=None, palette=None):
        self.w, self.h = w, h
        self.pix = pix if pix is not None else [0] * (w * h)
        self.palette = list(palette or [(0, 0, 0)] * 16)

    def get(self, x, y):
        return self.pix[y * self.w + x]

    def put(self, x, y, v):
        self.pix[y * self.w + x] = v

    def copy(self):
        return IndexedImage(self.w, self.h, list(self.pix), list(self.palette))

    def crop(self, x0, y0, w, h):
        out = IndexedImage(w, h, None, self.palette)
        for y in range(h):
            sy = y0 + y
            if not (0 <= sy < self.h):
                continue
            for x in range(w):
                sx = x0 + x
                if 0 <= sx < self.w:
                    out.pix[y * w + x] = self.pix[sy * self.w + sx]
        return out

    def bbox(self):
        xs = [i % self.w for i, v in enumerate(self.pix) if v]
        if not xs:
            return None
        ys = [i // self.w for i, v in enumerate(self.pix) if v]
        return min(xs), min(ys), max(xs) + 1, max(ys) + 1

    def to_rgba(self, palette=None):
        pal = palette or self.palette
        out = bytearray(self.w * self.h * 4)
        for i, v in enumerate(self.pix):
            if v:
                r, g, b = pal[v] if v < len(pal) else (255, 0, 255)
                out[i * 4:i * 4 + 4] = bytes((r, g, b, 255))
        return bytes(out)


def read_png_indexed(path):
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    pos = 8
    w = h = bd = ct = 0
    plte = []
    idat = bytearray()
    while pos < len(data):
        ln = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bd, ct = struct.unpack_from(">IIBB", body, 0)
            if body[12] != 0:
                raise ValueError(f"interlaced PNG not supported: {path}")
        elif tag == b"PLTE":
            plte = [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]
        elif tag == b"IDAT":
            idat.extend(body)
    if ct != 3 or bd not in (4, 8):
        raise ValueError(f"{path}: not a 4/8-bit indexed PNG (ct={ct} bd={bd})")
    raw = zlib.decompress(bytes(idat))
    stride = w if bd == 8 else (w + 1) // 2
    recon = _unfilter(raw, h, stride, 1)
    if bd == 8:
        pix = list(recon)
    else:
        pix = [0] * (w * h)
        for y in range(h):
            row = y * stride
            for x in range(w):
                byte = recon[row + (x >> 1)]
                pix[y * w + x] = (byte >> 4) if (x & 1) == 0 else (byte & 0xF)
    return IndexedImage(w, h, pix, plte)


def read_png_rgba(path):
    """Any 8-bit PNG (indexed, RGB, RGBA) -> (w, h, rgba bytes). Indexed index 0 = transparent."""
    data = open(path, "rb").read()
    pos = 8
    ct = bd = 0
    trns = None
    while pos < len(data):
        ln = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bd, ct = struct.unpack_from(">IIBB", body, 0)
        elif tag == b"tRNS":
            trns = body
    if ct == 3:
        img = read_png_indexed(path)
        return img.w, img.h, img.to_rgba()
    pos = 8
    idat = bytearray()
    while pos < len(data):
        ln = struct.unpack_from(">I", data, pos)[0]
        if data[pos + 4:pos + 8] == b"IDAT":
            idat.extend(data[pos + 8:pos + 8 + ln])
        pos += 12 + ln
    bpp = {6: 4, 2: 3, 0: 1, 4: 2}[ct]
    recon = _unfilter(zlib.decompress(bytes(idat)), h, w * bpp, bpp)
    out = bytearray(w * h * 4)
    for i in range(w * h):
        if ct == 6:
            out[i * 4:i * 4 + 4] = recon[i * 4:i * 4 + 4]
        elif ct == 2:
            out[i * 4:i * 4 + 3] = recon[i * 3:i * 3 + 3]
            out[i * 4 + 3] = 255
        elif ct == 0:
            out[i * 4:i * 4 + 4] = bytes((recon[i],) * 3 + (255,))
        else:
            out[i * 4:i * 4 + 4] = bytes((recon[i * 2],) * 3 + (recon[i * 2 + 1],))
    del trns
    return w, h, bytes(out)


def write_png_rgba(path, w, h, rgba):
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def hstrip_rgba(frames, fw, fh):
    """[rgba bytes of fw x fh] -> rgba bytes of a (len*fw) x fh horizontal strip."""
    n = len(frames)
    out = bytearray(fw * n * fh * 4)
    for i, fr in enumerate(frames):
        for y in range(fh):
            d = (y * fw * n + i * fw) * 4
            out[d:d + fw * 4] = fr[y * fw * 4:(y + 1) * fw * 4]
    return bytes(out)


def read_jasc_pal(path):
    lines = open(path).read().split()
    assert lines[0] == "JASC-PAL", path
    n = int(lines[2])
    return [tuple(int(v) for v in lines[3 + i * 3:6 + i * 3]) for i in range(n)]


# ---------------------------------------------------------------------------------------------------------------
# NNS G2D binary resources


def nns_blocks(data):
    out = {}
    off = struct.unpack_from("<H", data, 12)[0]
    for _ in range(struct.unpack_from("<H", data, 14)[0]):
        size = struct.unpack_from("<I", data, off + 4)[0]
        out[bytes(data[off:off + 4])] = data[off + 8:off + size]
        off += size
    return out


class Frame:
    __slots__ = ("index", "dur", "rot", "sx", "sy", "px", "py")

    def __init__(self, index, dur, rot=0, sx=1.0, sy=1.0, px=0, py=0):
        self.index, self.dur, self.rot, self.sx, self.sy, self.px, self.py = index, dur, rot, sx, sy, px, py


class Sequence:
    """An NNS animation sequence. mode: 1 forward, 2 forward loop, 3 reverse (ping-pong once), 4 reverse loop."""

    def __init__(self, frames, mode=1, loop_start=0):
        self.frames, self.mode, self.loop_start = frames, mode, loop_start

    @property
    def length(self):
        return sum(f.dur for f in self.frames)

    def at(self, t):
        """The frame shown at tick t (NNS: a 0-duration frame is never shown, except as a last one-shot hold)."""
        frames = self.frames
        total = self.length
        if total <= 0:
            return frames[0]
        if t >= total:
            if self.mode in (2, 4):
                pre = sum(f.dur for f in frames[:self.loop_start])
                loop_len = total - pre
                t = pre + ((t - pre) % loop_len if loop_len > 0 else 0)
            else:
                # hold on the last frame with a duration (a trailing 0-duration frame is the hold frame in NNS)
                return frames[-1] if frames[-1].dur == 0 else frames[-1]
        for f in frames:
            if t < f.dur:
                return f
            t -= f.dur
        return frames[-1]


def parse_knba(data):
    b = nns_blocks(data)[b"KNBA"]
    nseq, _nfr, seq_off, frame_off, res_off = struct.unpack_from("<HHIII", b, 0)
    seqs = []
    for s in range(nseq):
        n, loop_start, elem, _atype, mode, foff = struct.unpack_from("<HHHHII", b, seq_off + s * 16)
        frames = []
        for f in range(n):
            roff, dur, _ = struct.unpack_from("<IHH", b, frame_off + foff + f * 8)
            if elem == 0:
                frames.append(Frame(struct.unpack_from("<H", b, res_off + roff)[0], dur))
            elif elem == 1:
                i, rot, sx, sy, px, py = struct.unpack_from("<HHiihh", b, res_off + roff)
                frames.append(Frame(i, dur, rot, sx / 4096.0, sy / 4096.0, px, py))
            else:
                i, _pad, px, py = struct.unpack_from("<HHhh", b, res_off + roff)
                frames.append(Frame(i, dur, 0, 1.0, 1.0, px, py))
        seqs.append(Sequence(frames, mode, loop_start))
    return seqs


def parse_nmcr(data):
    """-> [[(anim_seq, x, y, cell_anim_instance), ...] per multi-cell]."""
    b = nns_blocks(data)[b"KBCM"]
    n, _, mc_off, hier_off = struct.unpack_from("<HHII", b, 0)
    out = []
    for m in range(n):
        nodes, _, hoff = struct.unpack_from("<HHI", b, mc_off + m * 8)
        lst = []
        for k in range(nodes):
            seq, x, y, attr = struct.unpack_from("<HhhH", b, hier_off + hoff + k * 8)
            lst.append((seq, x, y, (attr & 0xFF00) >> 8))
        out.append(lst)
    return out


# ---------------------------------------------------------------------------------------------------------------
# BW2 MCSS sprite


def _mirror(c, size):
    m = c % (2 * size)
    return m if m < size else 2 * size - 1 - m


def _texel(tex, x, y):
    """MCSS textures are set GX_TEXREPEAT_ST | GX_TEXFLIP_ST: coordinates outside the texture mirror."""
    if not (0 <= x < tex.w):
        x = _mirror(x, tex.w)
    if not (0 <= y < tex.h):
        y = _mirror(y, tex.h)
    return tex.pix[y * tex.w + x]


class McssSprite:
    """A BW2 multi-cell sprite from the decomp's extracted directory (sheet.png, normal.pal, mcss.bin,
    animations.nanr, multi_cells.nmcr, multi_animations.nmar)."""

    def __init__(self, d):
        self.dir = d
        self.tex = read_png_indexed(os.path.join(d, "sheet.png"))
        pal_path = os.path.join(d, "normal.pal")
        if os.path.exists(pal_path):
            self.tex.palette = read_jasc_pal(pal_path)
        binf = open(os.path.join(d, "mcss.bin"), "rb").read()
        count = struct.unpack_from("<I", binf, 0)[0]
        self.quads = []
        for c in range(count):
            q = struct.unpack_from("<12i", binf, 12 + c * 48)
            self.quads.append((q[:6], q[6:]))
        self.nanr = parse_knba(open(os.path.join(d, "animations.nanr"), "rb").read())
        self.nmcr = parse_nmcr(open(os.path.join(d, "multi_cells.nmcr"), "rb").read())
        self.nmar = parse_knba(open(os.path.join(d, "multi_animations.nmar"), "rb").read())

    @property
    def palette(self):
        return self.tex.palette

    def seq_length(self, seq):
        return self.nmar[seq].length

    def cell_box(self, c):
        q = self.quads[c][0]
        return q[4] // 4096, q[5] // 4096, q[2] // 4096, q[3] // 4096

    def frame(self, t, seq=0, size=(80, 80), origin=(40, 80)):
        """The sprite at tick t of multi-cell animation `seq`, as an IndexedImage. Mirrors
        MultiCellSpriteSystem_Draw: node 0 is drawn in front (so paint the last node first), each node's cell
        animation's SRT is applied about the node, then the cell's quad2 (if any) and quad."""
        out = IndexedImage(size[0], size[1], None, self.palette)
        whole = self.nmar[seq].at(t)
        ox, oy = origin[0] + whole.px, origin[1] + whole.py
        for anim_seq, nx0, ny0, _inst in reversed(self.nmcr[whole.index]):
            cf = self.nanr[anim_seq].at(t)
            nx, ny = ox + nx0 + cf.px, oy + ny0 + cf.py
            quad, quad2 = self.quads[cf.index]
            parts = [quad]
            if quad2[2] != 0:
                parts.append(quad2)  # quad2 is drawn first, so in front: paint it last
            for q in parts:
                self._draw_quad(out, q, nx, ny, cf)
        return out

    def _draw_quad(self, out, q, nx, ny, cf):
        qx, qy, qw, qh, qs, qt = q
        w, h, s, t = qw // 4096, qh // 4096, qs // 4096, qt // 4096
        rx, ry = qx / 256.0, qy / 256.0
        tex = self.tex
        if cf.rot == 0 and cf.sx == 1.0 and cf.sy == 1.0:
            left, top = nx + int(math.floor(rx)), ny - int(math.floor(ry))
            for v in range(h):
                oy = top + v
                if not (0 <= oy < out.h):
                    continue
                for u in range(w):
                    ox = left + u
                    if 0 <= ox < out.w:
                        p = _texel(tex, s + u, t + v)
                        if p:
                            out.pix[oy * out.w + ox] = p
            return
        # Rotated (clockwise on screen, G3_RotZ(-sin, cos)) and scaled about the node: inverse-map each pixel
        a = cf.rot * 2.0 * math.pi / 65536.0
        ca, sa = math.cos(a), math.sin(a)
        for oy in range(out.h):
            Y = oy + 0.5 - ny
            for ox in range(out.w):
                X = ox + 0.5 - nx
                lx = (X * ca + Y * sa) / cf.sx
                ly = (-X * sa + Y * ca) / cf.sy
                u = int(math.floor(lx - rx))
                v = int(math.floor(ly + ry))
                if 0 <= u < w and 0 <= v < h:
                    p = _texel(tex, s + u, t + v)
                    if p:
                        out.pix[oy * out.w + ox] = p


# ---------------------------------------------------------------------------------------------------------------
# Platinum NCER/NANR (JSON) composer

OAM_SIZES = {  # (shape, size) -> (w, h)
    (0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64),
    (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16), (1, 3): (64, 32),
    (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32), (2, 3): (32, 64),
}
PT_FRAME = 80
PT_FRAME_BYTES = PT_FRAME * PT_FRAME // 2  # 4bpp


class PlatinumCellAnim:
    """A Platinum trainer front (or back): front.png (80 x (81*N-1), frames one pixel apart), front_cell.json,
    front_anim.json. Each cell is a VRAM-transfer cell: transferData[cell].offset / 3200 is the frame it shows; its
    OAMs lay the frame's 80x80 out in 64x64 / 16x32 / 32x16 / 16x16 pieces (ncgr_cell_gen packs the frame's pixels
    in OAM order), placed at the OAMs' coordinates around the cell origin (the frame centre)."""

    def __init__(self, class_dir, kind="front"):
        self.sheet = read_png_indexed(os.path.join(class_dir, f"{kind}.png"))
        self.cells = json.load(open(os.path.join(class_dir, f"{kind}_cell.json")))
        self.anim = json.load(open(os.path.join(class_dir, f"{kind}_anim.json")))
        self.nframes = (self.sheet.h + 1) // (PT_FRAME + 1)
        self.seqs = []
        results = self.anim.get("animationResults", [])
        for s in self.anim["sequences"]:
            frames = []
            for fd in s["frameData"]:
                rid = fd["resultId"]
                cell = results[rid]["index"] if rid < len(results) else rid
                frames.append(Frame(cell, fd["frameDelay"]))
            self.seqs.append(Sequence(frames, s.get("playbackMode", 1), s.get("loopStartFrame", 0)))

    @property
    def palette(self):
        return self.sheet.palette

    def frame_of_cell(self, c):
        td = self.cells.get("transferData")
        if self.cells.get("vramTransferEnabled") and td and c < len(td):
            return min(td[c]["offset"] // PT_FRAME_BYTES, self.nframes - 1)
        return min(c, self.nframes - 1)

    def draw_cell(self, c, size=(80, 80), origin=(40, 40)):
        """Cell c composed at `origin` (the cell's (0, 0)), as an IndexedImage."""
        out = IndexedImage(size[0], size[1], None, self.palette)
        cell = self.cells["cells"][c]
        fi = self.frame_of_cell(c)
        fy = fi * (PT_FRAME + 1)
        oams = cell["OAM"]
        # The pieces' places in the 80x80 frame: OAM coordinates relative to the cell's first (top-left) OAM
        bx = min(o["Attr1"]["XCoordinate"] for o in oams)
        by = min(o["Attr0"]["YCoordinate"] for o in oams)
        for o in reversed(oams):  # OAM 0 has the highest priority: paint it last
            x = o["Attr1"]["XCoordinate"]
            y = o["Attr0"]["YCoordinate"]
            w, h = OAM_SIZES[(o["Attr0"]["Shape"], o["Attr1"]["Size"])]
            hf = cell["cellAttrs"].get("hFlip", False)
            sx0, sy0 = x - bx, y - by
            for v in range(h):
                oy = origin[1] + y + v
                if not (0 <= oy < out.h) or sy0 + v >= PT_FRAME:
                    continue
                for u in range(w):
                    ox = origin[0] + x + u
                    if not (0 <= ox < out.w) or sx0 + u >= PT_FRAME:
                        continue
                    p = self.sheet.pix[(fy + sy0 + v) * self.sheet.w + sx0 + u]
                    if p:
                        out.pix[oy * out.w + ox] = p
            del hf
        return out
