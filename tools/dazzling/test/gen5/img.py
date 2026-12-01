"""Stdlib-only image helpers for the Gen 5 battle suite: BMP in, PNG out, rect overlays,
nearest-neighbour downscale and contact sheets. Images are (w, h, bytearray RGB)."""
import struct
import zlib


def load_bmp(path):
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"BM":
        raise ValueError(f"not a BMP: {path}")
    off = struct.unpack_from("<I", data, 10)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    if bpp not in (24, 32):
        raise ValueError(f"unsupported BMP depth {bpp}: {path}")
    bottom_up = h > 0
    h = abs(h)
    bpb = bpp // 8
    stride = (w * bpb + 3) & ~3
    out = bytearray(w * h * 3)
    for y in range(h):
        sy = h - 1 - y if bottom_up else y
        row = data[off + sy * stride: off + sy * stride + w * bpb]
        o = y * w * 3
        if bpb == 3:
            out[o:o + w * 3] = row
            # BGR -> RGB
            out[o:o + w * 3:3], out[o + 2:o + w * 3:3] = row[2::3], row[0::3]
        else:
            out[o:o + w * 3:3] = row[2::4]
            out[o + 1:o + w * 3:3] = row[1::4]
            out[o + 2:o + w * 3:3] = row[0::4]
    return w, h, out


def save_png(path, img):
    w, h, rgb = img
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgb[y * w * 3:(y + 1) * w * 3]

    def chunk(kind, payload):
        c = struct.pack(">I", len(payload)) + kind + payload
        return c + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
        f.write(chunk(b"IEND", b""))


def scale_to(img, nw, nh):
    w, h, rgb = img
    out = bytearray(nw * nh * 3)
    xs = [min(w - 1, (x * w) // nw) * 3 for x in range(nw)]
    for y in range(nh):
        sy = min(h - 1, (y * h) // nh)
        src = sy * w * 3
        o = y * nw * 3
        for x, sx in enumerate(xs):
            out[o + x * 3:o + x * 3 + 3] = rgb[src + sx:src + sx + 3]
    return nw, nh, out


def blank(w, h, color=(24, 24, 28)):
    return w, h, bytearray(bytes(color) * (w * h))


def paste(dst, src, ox, oy):
    dw, dh, drgb = dst
    sw, sh, srgb = src
    for y in range(sh):
        ty = oy + y
        if ty < 0 or ty >= dh:
            continue
        x0 = max(0, -ox)
        x1 = min(sw, dw - ox)
        if x1 <= x0:
            continue
        drgb[(ty * dw + ox + x0) * 3:(ty * dw + ox + x1) * 3] = srgb[(y * sw + x0) * 3:(y * sw + x1) * 3]


def draw_rect(img, rect, color, thickness=2):
    """rect = (x, y, w, h) in image pixels; outline only."""
    w, h, rgb = img
    x0, y0 = int(round(rect[0])), int(round(rect[1]))
    x1, y1 = int(round(rect[0] + rect[2])), int(round(rect[1] + rect[3]))
    c = bytes(color)
    for t in range(thickness):
        for x in range(max(0, x0), min(w, x1 + 1)):
            for y in (y0 + t, y1 - t):
                if 0 <= y < h:
                    rgb[(y * w + x) * 3:(y * w + x) * 3 + 3] = c
        for y in range(max(0, y0), min(h, y1 + 1)):
            for x in (x0 + t, x1 - t):
                if 0 <= x < w:
                    rgb[(y * w + x) * 3:(y * w + x) * 3 + 3] = c


def draw_cross(img, x, y, color, size=6):
    w, h, rgb = img
    c = bytes(color)
    x, y = int(round(x)), int(round(y))
    for d in range(-size, size + 1):
        for (px, py) in ((x + d, y), (x, y + d), (x + d, y + 1), (x + 1, y + d)):
            if 0 <= px < w and 0 <= py < h:
                rgb[(py * w + px) * 3:(py * w + px) * 3 + 3] = c


def contact_sheet(images, cols, tile_w, labels=None, pad=4):
    """Tiles of the same aspect; returns an image. labels are ignored beyond a colour bar
    (no font in the stdlib); the HTML report carries the captions."""
    if not images:
        return blank(16, 16)
    w0, h0, _ = images[0]
    tile_h = max(1, tile_w * h0 // w0)
    rows = (len(images) + cols - 1) // cols
    sheet = blank(cols * (tile_w + pad) + pad, rows * (tile_h + pad) + pad)
    for i, im in enumerate(images):
        t = scale_to(im, tile_w, tile_h)
        paste(sheet, t, pad + (i % cols) * (tile_w + pad), pad + (i // cols) * (tile_h + pad))
    return sheet
