#!/usr/bin/env python3
"""Nintendo DS BMD0 (NSBMD: MDL0 + TEX0) to crisp nearest-neighbor glTF/GLB converter.

Converts Black 2 / White 2 battle fields & circular stage pads from a/0/1/1
into lightweight, pixel-exact GLBs (vertex colors + DS textures + exact
GROUND_POSITIONS from pokebw2 view_stage.c) for native Metal/Vulkan rendering.
"""
import base64
import json
import math
import os
import struct
import zlib

# pokebw2 src/battle/view/view_stage.c GROUND_POSITIONS
BW2_GROUND_NEAR_Z = 0x572F / 4096.0   # +5.4489746
BW2_GROUND_FAR_Z = -0xCB7D / 4096.0   # -12.7180176


def _png_encode_rgba(w: int, h: int, rgba: bytes) -> bytes:
    """Minimal stdlib PNG encoder for RGBA8 images."""
    raw = bytearray()
    stride = w * 4
    for y in range(h):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


def _read_dict(buf: bytes, off: int):
    """Parse NNSG3dResDict -> list of (name: str, entry_bytes: bytes)."""
    rev, count, size_blk, _dummy, ofs_entry = struct.unpack_from("<BBHHH", buf, off)
    pos = off + ofs_entry
    entry_size, _ofs_name = struct.unpack_from("<HH", buf, pos)
    pos += 4
    entries = [buf[pos + i * entry_size : pos + (i + 1) * entry_size] for i in range(count)]
    pos += count * entry_size
    names = [
        buf[pos + i * 16 : pos + (i + 1) * 16].split(b"\x00", 1)[0].decode("ascii", "replace")
        for i in range(count)
    ]
    return list(zip(names, entries))


def _bgr555_to_rgb(val: int):
    r = (val & 31) * 255 // 31
    g = ((val >> 5) & 31) * 255 // 31
    b = ((val >> 10) & 31) * 255 // 31
    return r, g, b


def _parse_tex0(buf: bytes, tex_off: int):
    """Parse TEX0 block -> (textures_by_name, palettes_by_name)."""
    # NNSG3dResTex layout (from libntrsystem res_struct.h):
    # +0: header (8 B: tag + size)
    # +8: texInfo (16 B): vramKey(4), sizeTex(2), ofsDict(2), flag(2), dummy(2), ofsTex(4)
    # +24: tex4x4Info (20 B): vramKey(4), sizeTex(2), ofsDict(2), flag(2), dummy(2), ofsTex(4), ofsTexPlttIdx(4)
    # +44: plttInfo (16 B): vramKey(4), sizePltt(2), flag(2), ofsDict(2), dummy(2), ofsPlttData(4)
    # +60: dict (textures)
    tex_ofs_dict = struct.unpack_from("<H", buf, tex_off + 14)[0]
    tex_ofs_data = struct.unpack_from("<I", buf, tex_off + 20)[0]
    t4_ofs_data = struct.unpack_from("<I", buf, tex_off + 36)[0]
    t4_ofs_idx = struct.unpack_from("<I", buf, tex_off + 40)[0]
    pltt_ofs_dict = struct.unpack_from("<H", buf, tex_off + 52)[0]
    pltt_ofs_data = struct.unpack_from("<I", buf, tex_off + 56)[0]

    tex_dict = _read_dict(buf, tex_off + tex_ofs_dict)
    pltt_dict = _read_dict(buf, tex_off + pltt_ofs_dict)

    textures = {}
    for name, ent in tex_dict:
        tex_image_param, extra_param = struct.unpack_from("<II", ent, 0)
        offset = (tex_image_param & 0xFFFF) << 3
        w = 8 << ((tex_image_param >> 20) & 7)
        h = 8 << ((tex_image_param >> 23) & 7)
        fmt = (tex_image_param >> 26) & 7
        color0_trns = ((tex_image_param >> 29) & 1) != 0
        textures[name] = {
            "name": name,
            "offset": offset,
            "w": w,
            "h": h,
            "fmt": fmt,
            "color0_trns": color0_trns,
            "tex_base": tex_off + tex_ofs_data,
            "t4_base": tex_off + t4_ofs_data,
            "t4_idx_base": tex_off + t4_ofs_idx,
            "buf": buf,
        }

    palettes = {}
    for name, ent in pltt_dict:
        ofs_pltt, flag = struct.unpack_from("<HH", ent, 0)
        palettes[name] = {
            "name": name,
            "offset": tex_off + pltt_ofs_data + (ofs_pltt << 3),
            "buf": buf,
        }
    return textures, palettes


def _decode_ds_texture(tex, pltt):
    """Decode one DS texture + palette into (w, h, rgba_bytes)."""
    w, h, fmt = tex["w"], tex["h"], tex["fmt"]
    c0 = tex["color0_trns"]
    buf = tex["buf"]
    p_off = pltt["offset"] if pltt else 0
    out = bytearray(w * h * 4)

    def get_pltt_rgb(idx: int):
        if pltt is None:
            return (255, 255, 255)
        pos = p_off + idx * 2
        if pos + 2 > len(buf):
            return (255, 0, 255)
        return _bgr555_to_rgb(struct.unpack_from("<H", buf, pos)[0])

    data_off = tex["tex_base"] + tex["offset"]
    if fmt == 1:  # A3I5 (1 byte/px: low 5 = idx, high 3 = alpha)
        for i in range(w * h):
            b = buf[data_off + i] if data_off + i < len(buf) else 0
            r, g, bl = get_pltt_rgb(b & 31)
            a = ((b >> 5) & 7) * 255 // 7
            out[i * 4 : i * 4 + 4] = bytes((r, g, bl, a))
    elif fmt == 2:  # 4-color palette (2bpp)
        for i in range(w * h):
            byte = buf[data_off + (i >> 2)] if data_off + (i >> 2) < len(buf) else 0
            idx = (byte >> ((i & 3) * 2)) & 3
            if idx == 0 and c0:
                out[i * 4 : i * 4 + 4] = b"\x00\x00\x00\x00"
            else:
                r, g, bl = get_pltt_rgb(idx)
                out[i * 4 : i * 4 + 4] = bytes((r, g, bl, 255))
    elif fmt == 3:  # 16-color palette (4bpp)
        for i in range(w * h):
            byte = buf[data_off + (i >> 1)] if data_off + (i >> 1) < len(buf) else 0
            idx = (byte >> ((i & 1) * 4)) & 15
            if idx == 0 and c0:
                out[i * 4 : i * 4 + 4] = b"\x00\x00\x00\x00"
            else:
                r, g, bl = get_pltt_rgb(idx)
                out[i * 4 : i * 4 + 4] = bytes((r, g, bl, 255))
    elif fmt == 4:  # 256-color palette (8bpp)
        for i in range(w * h):
            idx = buf[data_off + i] if data_off + i < len(buf) else 0
            if idx == 0 and c0:
                out[i * 4 : i * 4 + 4] = b"\x00\x00\x00\x00"
            else:
                r, g, bl = get_pltt_rgb(idx)
                out[i * 4 : i * 4 + 4] = bytes((r, g, bl, 255))
    elif fmt == 5:  # 4x4 compressed (Tex4x4)
        t4_off = tex["t4_base"] + tex["offset"]
        idx_off = tex["t4_idx_base"] + (tex["offset"] >> 1)
        bw, bh = w // 4, h // 4
        for by in range(bh):
            for bx in range(bw):
                bidx = by * bw + bx
                texel = struct.unpack_from("<I", buf, t4_off + bidx * 4)[0]
                pidx_word = struct.unpack_from("<H", buf, idx_off + bidx * 2)[0]
                pal_addr = (pidx_word & 0x3FFF) * 2  # in 16-bit colors relative to p_off
                mode = (pidx_word >> 14) & 3
                c = [get_pltt_rgb(pal_addr + k) for k in range(4)]
                cols = [None] * 4
                if mode == 0:
                    cols = [(*c[0], 255), (*c[1], 255), (*c[2], 255), (0, 0, 0, 0)]
                elif mode == 1:
                    m = tuple((c[0][k] + c[1][k]) // 2 for k in range(3))
                    cols = [(*c[0], 255), (*c[1], 255), (*m, 255), (0, 0, 0, 0)]
                elif mode == 2:
                    cols = [(*c[0], 255), (*c[1], 255), (*c[2], 255), (*c[3], 255)]
                else:
                    m1 = tuple((c[0][k] * 5 + c[1][k] * 3) // 8 for k in range(3))
                    m2 = tuple((c[0][k] * 3 + c[1][k] * 5) // 8 for k in range(3))
                    cols = [(*c[0], 255), (*c[1], 255), (*m1, 255), (*m2, 255)]
                for py in range(4):
                    for px in range(4):
                        ci = (texel >> ((py * 4 + px) * 2)) & 3
                        oi = ((by * 4 + py) * w + (bx * 4 + px)) * 4
                        out[oi : oi + 4] = bytes(cols[ci])
    elif fmt == 6:  # A5I3
        for i in range(w * h):
            b = buf[data_off + i] if data_off + i < len(buf) else 0
            r, g, bl = get_pltt_rgb(b & 7)
            a = ((b >> 3) & 31) * 255 // 31
            out[i * 4 : i * 4 + 4] = bytes((r, g, bl, a))
    elif fmt == 7:  # Direct 16-bit ABGR1555
        for i in range(w * h):
            val = struct.unpack_from("<H", buf, data_off + i * 2)[0]
            r, g, bl = _bgr555_to_rgb(val)
            a = 255 if (val & 0x8000) else 0
            out[i * 4 : i * 4 + 4] = bytes((r, g, bl, a))
    else:
        for i in range(w * h):
            out[i * 4 : i * 4 + 4] = b"\xff\xff\xff\xff"
    return w, h, bytes(out)


def _mat4_identity():
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mat4_mul(a, b):
    r = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            r[i][j] = sum(a[i][k] * b[k][j] for k in range(4))
    return r


def _mat4_apply_pt(m, x, y, z):
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
        m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
        m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
    )


def _parse_node_srt(buf: bytes, off: int):
    """Parse NNSG3dResNodeData -> 4x4 transform matrix (row-major, translation in col 3)."""
    flag = struct.unpack_from("<H", buf, off)[0]
    p = off + 4
    tx = ty = tz = 0.0
    if not (flag & 0x0001):  # translation present
        tx, ty, tz = [v / 4096.0 for v in struct.unpack_from("<3i", buf, p)]
        p += 12
    rot = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    if flag & 0x0008:  # pivot matrix
        a = struct.unpack_from("<h", buf, off + 2)[0] / 4096.0
        b = struct.unpack_from("<h", buf, p)[0] / 4096.0
        p += 2
        c = struct.unpack_from("<h", buf, p)[0] / 4096.0
        p += 2
        piv = (flag >> 4) & 0xF
        neg = (flag >> 8) & 1
        c_neg = (flag >> 9) & 1
        d_neg = (flag >> 10) & 1
        # Standard NNS_G3D pivot reconstruction (3x3 row-major)
        # piv = row*3 + col where +/-1 sits
        pr, pc = piv // 3, piv % 3
        rot = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
        rot[pr][pc] = -1.0 if neg else 1.0
        rem_r = [r for r in range(3) if r != pr]
        rem_c = [cc for cc in range(3) if cc != pc]
        rot[rem_r[0]][rem_c[0]] = a
        rot[rem_r[0]][rem_c[1]] = b
        rot[rem_r[1]][rem_c[0]] = -b if c_neg else b
        rot[rem_r[1]][rem_c[1]] = -a if d_neg else a
    elif not (flag & 0x0002):  # full 3x3 rotation (first element in high 16 of flag word!)
        m00 = struct.unpack_from("<h", buf, off + 2)[0] / 4096.0
        vals = [v / 4096.0 for v in struct.unpack_from("<8h", buf, p)]
        p += 16
        # DS matrix layout is row-vector * M; transpose to column-vector M^T * v
        rot = [
            [m00, vals[2], vals[5]],
            [vals[0], vals[3], vals[6]],
            [vals[1], vals[4], vals[7]],
        ]
    sx = sy = sz = 1.0
    if not (flag & 0x0004):  # scale present
        sx, sy, sz = [v / 4096.0 for v in struct.unpack_from("<3i", buf, p)]
        p += 12
    m = [
        [rot[0][0] * sx, rot[0][1] * sy, rot[0][2] * sz, tx],
        [rot[1][0] * sx, rot[1][1] * sy, rot[1][2] * sz, ty],
        [rot[2][0] * sx, rot[2][1] * sy, rot[2][2] * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]
    return m


def _sign_ext(val: int, bits: int) -> int:
    sign = 1 << (bits - 1)
    return (val & (sign - 1)) - (val & sign)


def _decode_dl(dl: bytes, pos_scale: float, cur_mtx, mtx_stack, tex_w: int, tex_h: int,
               uv_scale=(1.0, 1.0), uv_trans=(0.0, 0.0), default_color=(1.0, 1.0, 1.0)):
    """Execute Nintendo DS GX geometry display list -> list of triangles (v0, v1, v2)."""
    tris = []
    pos = 0
    n = len(dl)
    prim_mode = -1
    prim_verts = []

    vx = vy = vz = 0.0
    tu = tv = 0.0
    cr, cg, cb = default_color
    nx, ny, nz = 0.0, 1.0, 0.0
    active_mtx = cur_mtx

    def emit_vert():
        px, py, pz = _mat4_apply_pt(active_mtx, vx * pos_scale, vy * pos_scale, vz * pos_scale)
        u = (tu / float(max(1, tex_w))) * uv_scale[0] + uv_trans[0]
        v = (tv / float(max(1, tex_h))) * uv_scale[1] + uv_trans[1]
        vtx = (px, py, pz, nx, ny, nz, u, v, cr, cg, cb)
        prim_verts.append(vtx)
        cnt = len(prim_verts)
        if prim_mode == 0:  # separate triangles
            if cnt == 3:
                tris.append((prim_verts[0], prim_verts[1], prim_verts[2]))
                prim_verts.clear()
        elif prim_mode == 1:  # separate quads
            if cnt == 4:
                tris.append((prim_verts[0], prim_verts[1], prim_verts[2]))
                tris.append((prim_verts[0], prim_verts[2], prim_verts[3]))
                prim_verts.clear()
        elif prim_mode == 2:  # triangle strip
            if cnt >= 3:
                if (cnt & 1) == 1:
                    tris.append((prim_verts[cnt - 3], prim_verts[cnt - 2], prim_verts[cnt - 1]))
                else:
                    tris.append((prim_verts[cnt - 2], prim_verts[cnt - 3], prim_verts[cnt - 1]))
        elif prim_mode == 3:  # quad strip
            if cnt >= 4 and (cnt & 1) == 0:
                tris.append((prim_verts[cnt - 4], prim_verts[cnt - 3], prim_verts[cnt - 1]))
                tris.append((prim_verts[cnt - 4], prim_verts[cnt - 1], prim_verts[cnt - 2]))

    PARAM_COUNTS = {
        0x00: 0, 0x10: 1, 0x11: 0, 0x12: 1, 0x13: 1, 0x14: 1, 0x15: 0,
        0x16: 16, 0x17: 12, 0x18: 16, 0x19: 12, 0x1A: 9, 0x1B: 3, 0x1C: 3,
        0x20: 1, 0x21: 1, 0x22: 1, 0x23: 2, 0x24: 1, 0x25: 1, 0x26: 1, 0x27: 1, 0x28: 1,
        0x29: 1, 0x2A: 1, 0x2B: 1, 0x30: 1, 0x31: 1, 0x32: 1, 0x33: 1, 0x34: 32,
        0x40: 1, 0x41: 0, 0x50: 1, 0x60: 1, 0x70: 3, 0x71: 2, 0x72: 1,
    }

    while pos + 4 <= n:
        cmds = dl[pos : pos + 4]
        pos += 4
        for cmd in cmds:
            if cmd == 0x00:
                continue
            pc = PARAM_COUNTS.get(cmd, 0)
            if pos + pc * 4 > n:
                return tris
            params = struct.unpack_from(f"<{pc}I", dl, pos) if pc else ()
            pos += pc * 4

            if cmd == 0x14:  # MTX_RESTORE
                slot = params[0] & 0x1F
                if slot in mtx_stack:
                    active_mtx = mtx_stack[slot]
            elif cmd == 0x1B:  # MTX_SCALE
                sx, sy, sz = [_sign_ext(v, 32) / 4096.0 for v in params]
                sm = [[sx, 0, 0, 0], [0, sy, 0, 0], [0, 0, sz, 0], [0, 0, 0, 1]]
                active_mtx = _mat4_mul(active_mtx, sm)
            elif cmd == 0x1C:  # MTX_TRANS
                tx, ty, tz = [_sign_ext(v, 32) / 4096.0 for v in params]
                tm = [[1, 0, 0, tx], [0, 1, 0, ty], [0, 0, 1, tz], [0, 0, 0, 1]]
                active_mtx = _mat4_mul(active_mtx, tm)
            elif cmd == 0x20:  # COLOR (BGR555)
                r, g, b = _bgr555_to_rgb(params[0] & 0x7FFF)
                cr, cg, cb = r / 255.0, g / 255.0, b / 255.0
            elif cmd == 0x21:  # NORMAL
                nx = _sign_ext(params[0] & 0x3FF, 10) / 512.0
                ny = _sign_ext((params[0] >> 10) & 0x3FF, 10) / 512.0
                nz = _sign_ext((params[0] >> 20) & 0x3FF, 10) / 512.0
            elif cmd == 0x22:  # TEXCOORD (12.4 fixed s16)
                tu = _sign_ext(params[0] & 0xFFFF, 16) / 16.0
                tv = _sign_ext((params[0] >> 16) & 0xFFFF, 16) / 16.0
            elif cmd == 0x23:  # VTX_16 (4.12 fixed s16)
                vx = _sign_ext(params[0] & 0xFFFF, 16) / 4096.0
                vy = _sign_ext((params[0] >> 16) & 0xFFFF, 16) / 4096.0
                vz = _sign_ext(params[1] & 0xFFFF, 16) / 4096.0
                emit_vert()
            elif cmd == 0x24:  # VTX_10 (4.6 fixed s10)
                vx = _sign_ext(params[0] & 0x3FF, 10) / 64.0
                vy = _sign_ext((params[0] >> 10) & 0x3FF, 10) / 64.0
                vz = _sign_ext((params[0] >> 20) & 0x3FF, 10) / 64.0
                emit_vert()
            elif cmd == 0x25:  # VTX_XY
                vx = _sign_ext(params[0] & 0xFFFF, 16) / 4096.0
                vy = _sign_ext((params[0] >> 16) & 0xFFFF, 16) / 4096.0
                emit_vert()
            elif cmd == 0x26:  # VTX_XZ
                vx = _sign_ext(params[0] & 0xFFFF, 16) / 4096.0
                vz = _sign_ext((params[0] >> 16) & 0xFFFF, 16) / 4096.0
                emit_vert()
            elif cmd == 0x27:  # VTX_YZ
                vy = _sign_ext(params[0] & 0xFFFF, 16) / 4096.0
                vz = _sign_ext((params[0] >> 16) & 0xFFFF, 16) / 4096.0
                emit_vert()
            elif cmd == 0x28:  # VTX_DIFF (s10 / 4096)
                vx += _sign_ext(params[0] & 0x3FF, 10) / 4096.0
                vy += _sign_ext((params[0] >> 10) & 0x3FF, 10) / 4096.0
                vz += _sign_ext((params[0] >> 20) & 0x3FF, 10) / 4096.0
                emit_vert()
            elif cmd == 0x40:  # BEGIN_VTXS
                prim_mode = params[0] & 3
                prim_verts.clear()
            elif cmd == 0x41:  # END_VTXS
                prim_mode = -1
                prim_verts.clear()
    return tris


def parse_bmd0_meshes(bmd: bytes, translate=(0.0, 0.0, 0.0), scale=1.0, flip_z=False):
    """Parse a BMD0 binary -> list of primitive dicts {tex_png, wrap_s, wrap_t, alpha_mode, double_sided, tris}."""
    assert bmd[:4] == b"BMD0", f"Not BMD0: {bmd[:4]!r}"
    nblk = struct.unpack_from("<H", bmd, 14)[0]
    offs = [struct.unpack_from("<I", bmd, 16 + 4 * i)[0] for i in range(nblk)]
    mdl_off = offs[0]
    tex_off = None
    for o in offs[1:]:
        if bmd[o : o + 4] == b"TEX0":
            tex_off = o
            break

    textures, palettes = _parse_tex0(bmd, tex_off) if tex_off is not None else ({}, {})
    models = _read_dict(bmd, mdl_off + 8)
    out_prims = []

    root_mtx = [
        [scale, 0.0, 0.0, translate[0]],
        [0.0, scale, 0.0, translate[1]],
        [0.0, 0.0, -scale if flip_z else scale, translate[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]

    for _mname, ment in models:
        mo = mdl_off + struct.unpack_from("<I", ment, 0)[0]
        _msz, sbc_off, mat_off, shp_off, _env_off = struct.unpack_from("<5I", bmd, mo)
        pos_scale = struct.unpack_from("<i", bmd, mo + 28)[0] / 4096.0

        # Nodes dict is at mo + 64 (after NNSG3dResMdlInfo = 64 bytes; Wait: header 20 + info 44 = 64!)
        node_info_off = mo + 64
        node_dict = _read_dict(bmd, node_info_off)
        node_mats = []
        for _nname, nent in node_dict:
            noff = node_info_off + struct.unpack_from("<I", nent, 0)[0]
            node_mats.append(_parse_node_srt(bmd, noff))

        # Materials
        mat_base = mo + mat_off
        ofs_tex_to_mat, ofs_pltt_to_mat = struct.unpack_from("<HH", bmd, mat_base)
        mat_dict = _read_dict(bmd, mat_base + 4)
        tex_to_mat = _read_dict(bmd, mat_base + ofs_tex_to_mat)
        pltt_to_mat = _read_dict(bmd, mat_base + ofs_pltt_to_mat)

        mat_tex_name = {}
        for tname, tent in tex_to_mat:
            tofs, num_m, _bound = struct.unpack_from("<HBB", tent, 0)
            for k in range(num_m):
                mid = bmd[mat_base + tofs + k]
                mat_tex_name[mid] = tname

        mat_pltt_name = {}
        for pname, pent in pltt_to_mat:
            pofs, num_m, _bound = struct.unpack_from("<HBB", pent, 0)
            for k in range(num_m):
                mid = bmd[mat_base + pofs + k]
                mat_pltt_name[mid] = pname

        materials = []
        for mid, (mname, mentry) in enumerate(mat_dict):
            md_off = mat_base + struct.unpack_from("<I", mentry, 0)[0]
            item_tag, sz_mat, diff_amb, spec_emi, poly_attr, poly_mask, tex_param, tex_mask, tex_pltt_base, flag, orig_w, orig_h = (
                struct.unpack_from("<HHIIIIIIHHHH", bmd, md_off)
            )
            uv_scale = (1.0, 1.0)
            uv_trans = (0.0, 0.0)
            p = md_off + 44
            if not (flag & 0x0002):  # tex scale
                su, sv = struct.unpack_from("<2i", bmd, p)
                uv_scale = (su / 4096.0, sv / 4096.0)
                p += 8
            if not (flag & 0x0004):  # tex rot (sin, cos)
                p += 8
            if not (flag & 0x0008):  # tex trans
                tu, tv = struct.unpack_from("<2i", bmd, p)
                uv_trans = (tu / 4096.0, tv / 4096.0)
                p += 8
            alpha_val = (poly_attr >> 16) & 31
            cull_bits = (poly_attr >> 6) & 3
            double_sided = (cull_bits == 3)
            rep_s = bool(tex_param & (1 << 16))
            rep_t = bool(tex_param & (1 << 17))
            flip_s = bool(tex_param & (1 << 18))
            flip_t = bool(tex_param & (1 << 19))
            wrap_s = 33648 if (rep_s and flip_s) else (10497 if rep_s else 33071)
            wrap_t = 33648 if (rep_t and flip_t) else (10497 if rep_t else 33071)
            # Diffuse color when material doesn't use vertex colors
            dr, dg, db = _bgr555_to_rgb(diff_amb & 0x7FFF)
            er, eg, eb = _bgr555_to_rgb(spec_emi & 0x7FFF)
            # Use max(diffuse, emission) so unlit DS battle grounds stay bright and vibrant
            def_col = (min(255, dr + er) / 255.0, min(255, dg + eg) / 255.0, min(255, db + eb) / 255.0)
            if (diff_amb & 0x8000) and (dr + dg + db) > 0:
                def_col = (dr / 255.0, dg / 255.0, db / 255.0)

            tname = mat_tex_name.get(mid)
            pname = mat_pltt_name.get(mid)
            tex = textures.get(tname) if tname else None
            pltt = palettes.get(pname) if pname else None
            png_bytes = None
            tw, th = orig_w or 64, orig_h or 64
            has_alpha = False
            if tex is not None:
                tw, th, rgba = _decode_ds_texture(tex, pltt)
                # Detect if any pixel is semi-transparent or cutout
                alphas = rgba[3::4]
                min_a = min(alphas) if alphas else 255
                has_alpha = (min_a < 255) or (alpha_val > 0 and alpha_val < 31)
                png_bytes = _png_encode_rgba(tw, th, rgba)
            materials.append({
                "name": mname,
                "tex_png": png_bytes,
                "tw": tw,
                "th": th,
                "uv_scale": uv_scale,
                "uv_trans": uv_trans,
                "wrap_s": wrap_s,
                "wrap_t": wrap_t,
                "alpha": (alpha_val / 31.0) if alpha_val > 0 else 1.0,
                "has_alpha": has_alpha,
                "double_sided": double_sided,
                "def_col": def_col,
            })

        # Shapes
        shp_base = mo + shp_off
        shp_dict = _read_dict(bmd, shp_base)
        shapes = []
        for sname, sentry in shp_dict:
            sd_off = shp_base + struct.unpack_from("<I", sentry, 0)[0]
            _tag, _sz, _flags, dl_ofs, dl_sz = struct.unpack_from("<HHIII", bmd, sd_off)
            shapes.append(bmd[sd_off + dl_ofs : sd_off + dl_ofs + dl_sz])

        # Execute SBC bytecode to bind node transforms, materials, and shapes!
        sbc_pos = mo + sbc_off
        mtx_stack = {}
        node_world = {0: root_mtx}
        cur_mtx = root_mtx
        cur_mat = 0
        sbc_end = mo + mat_off

        while sbc_pos < sbc_end:
            op = bmd[sbc_pos]
            cmd = op & 0x1F
            opt = (op >> 5) & 0x7
            if cmd == 0x00:  # NOP
                sbc_pos += 1
            elif cmd == 0x01:  # RET
                break
            elif cmd == 0x02:  # NODE
                sbc_pos += 3
            elif cmd == 0x03:  # MTX
                slot = bmd[sbc_pos + 1]
                cur_mtx = mtx_stack.get(slot, root_mtx)
                sbc_pos += 2
            elif cmd == 0x04:  # MAT
                cur_mat = bmd[sbc_pos + 1]
                sbc_pos += 2
            elif cmd == 0x05:  # SHP
                sid = bmd[sbc_pos + 1]
                sbc_pos += 2
                if sid < len(shapes) and cur_mat < len(materials):
                    m = materials[cur_mat]
                    tris = _decode_dl(
                        shapes[sid], pos_scale, cur_mtx, mtx_stack,
                        m["tw"], m["th"], m["uv_scale"], m["uv_trans"], m["def_col"]
                    )
                    if tris:
                        out_prims.append({
                            "mat": m,
                            "tris": tris,
                        })
            elif cmd == 0x06:  # NODEDESC
                nid = bmd[sbc_pos + 1]
                pid = bmd[sbc_pos + 2]
                _dummy = bmd[sbc_pos + 3]
                sbc_pos += 4
                dst_slot = None
                src_slot = None
                if opt & 1:
                    dst_slot = bmd[sbc_pos]
                    sbc_pos += 1
                if opt & 2:
                    src_slot = bmd[sbc_pos]
                    sbc_pos += 1
                parent_m = mtx_stack.get(src_slot, root_mtx) if src_slot is not None else node_world.get(pid, root_mtx)
                local_m = node_mats[nid] if nid < len(node_mats) else _mat4_identity()
                cur_mtx = _mat4_mul(parent_m, local_m)
                node_world[nid] = cur_mtx
                if dst_slot is not None:
                    mtx_stack[dst_slot] = cur_mtx
            elif cmd == 0x07:  # BB
                sbc_pos += 2 + (1 if (opt & 1) else 0) + (1 if (opt & 2) else 0)
            elif cmd == 0x08:  # BBY
                sbc_pos += 2 + (1 if (opt & 1) else 0) + (1 if (opt & 2) else 0)
            elif cmd == 0x09:  # NODEMIX
                cnt = bmd[sbc_pos + 2]
                sbc_pos += 3 + cnt * 3
            elif cmd == 0x0A:  # CALLDL
                sbc_pos += 9
            elif cmd == 0x0B:  # POSSCALE
                sbc_pos += 1
            elif cmd == 0x0C:  # ENVMAP
                sbc_pos += 3
            elif cmd == 0x0D:  # PRJMAP
                sbc_pos += 3
            else:
                sbc_pos += 1
    return out_prims


def write_glb(prims, out_path: str):
    """Pack parsed DS primitives into a crisp nearest-neighbor GLB with vertex colors."""
    bin_buf = bytearray()
    buffer_views = []
    accessors = []
    images = []
    samplers = []
    textures = []
    materials = []
    gltf_prims = []

    def add_bv(data: bytes, target=None):
        while len(bin_buf) % 4 != 0:
            bin_buf.append(0)
        off = len(bin_buf)
        bin_buf.extend(data)
        bv = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target is not None:
            bv["target"] = target
        idx = len(buffer_views)
        buffer_views.append(bv)
        return idx

    sampler_cache = {}
    def get_sampler(ws, wt):
        key = (ws, wt)
        if key not in sampler_cache:
            sampler_cache[key] = len(samplers)
            # NEAREST (9728) for authentic crisp Gen 5 DS pixel art!
            samplers.append({"magFilter": 9728, "minFilter": 9728, "wrapS": ws, "wrapT": wt})
        return sampler_cache[key]

    for p in prims:
        m = p["mat"]
        tris = p["tris"]
        nverts = len(tris) * 3
        if nverts == 0:
            continue

        pos_b = bytearray()
        nrm_b = bytearray()
        uv_b = bytearray()
        col_b = bytearray()
        pmin = [1e9, 1e9, 1e9]
        pmax = [-1e9, -1e9, -1e9]

        for tri in tris:
            for v in tri:
                px, py, pz, nx, ny, nz, u, v_uv, cr, cg, cb = v
                pos_b.extend(struct.pack("<3f", px, py, pz))
                nrm_b.extend(struct.pack("<3f", nx, ny, nz))
                uv_b.extend(struct.pack("<2f", u, v_uv))
                col_b.extend(struct.pack("<4f", cr, cg, cb, m["alpha"]))
                pmin[0] = min(pmin[0], px); pmin[1] = min(pmin[1], py); pmin[2] = min(pmin[2], pz)
                pmax[0] = max(pmax[0], px); pmax[1] = max(pmax[1], py); pmax[2] = max(pmax[2], pz)

        bv_pos = add_bv(bytes(pos_b), 34962)
        bv_nrm = add_bv(bytes(nrm_b), 34962)
        bv_uv = add_bv(bytes(uv_b), 34962)
        bv_col = add_bv(bytes(col_b), 34962)

        acc_pos = len(accessors)
        accessors.append({"bufferView": bv_pos, "componentType": 5126, "count": nverts, "type": "VEC3", "min": pmin, "max": pmax})
        acc_nrm = len(accessors)
        accessors.append({"bufferView": bv_nrm, "componentType": 5126, "count": nverts, "type": "VEC3"})
        acc_uv = len(accessors)
        accessors.append({"bufferView": bv_uv, "componentType": 5126, "count": nverts, "type": "VEC2"})
        acc_col = len(accessors)
        accessors.append({"bufferView": bv_col, "componentType": 5126, "count": nverts, "type": "VEC4"})

        mat_idx = len(materials)
        pbr = {"baseColorFactor": [1.0, 1.0, 1.0, m["alpha"]], "metallicFactor": 0.0, "roughnessFactor": 1.0}
        if m["tex_png"] is not None:
            bv_img = add_bv(m["tex_png"])
            img_idx = len(images)
            images.append({"bufferView": bv_img, "mimeType": "image/png"})
            tex_idx = len(textures)
            textures.append({"sampler": get_sampler(m["wrap_s"], m["wrap_t"]), "source": img_idx})
            pbr["baseColorTexture"] = {"index": tex_idx}
        gmat = {
            "name": m["name"],
            "pbrMetallicRoughness": pbr,
            "doubleSided": True,
            "extensions": {"KHR_materials_unlit": {}},
        }
        if m["has_alpha"]:
            gmat["alphaMode"] = "BLEND" if m["alpha"] < 0.99 else "MASK"
            if gmat["alphaMode"] == "MASK":
                gmat["alphaCutoff"] = 0.25
        materials.append(gmat)

        gltf_prims.append({
            "attributes": {"POSITION": acc_pos, "NORMAL": acc_nrm, "TEXCOORD_0": acc_uv, "COLOR_0": acc_col},
            "material": mat_idx,
            "mode": 4,
        })

    while len(bin_buf) % 4 != 0:
        bin_buf.append(0)

    gltf = {
        "asset": {"version": "2.0", "generator": "dazzlingPlatinum-nsbmd_to_glb"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "bw2_stage"}],
        "meshes": [{"name": "bw2_stage", "primitives": gltf_prims}],
        "buffers": [{"byteLength": len(bin_buf)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
        "materials": materials,
    }
    if images:
        gltf["images"] = images
        gltf["samplers"] = samplers
        gltf["textures"] = textures

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_buf)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_len))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        f.write(struct.pack("<II", len(bin_buf), 0x004E4942))
        f.write(bin_buf)
    return len(gltf_prims), total_len



def _recolor_grass_pad_png(png_bytes: bytes) -> bytes:
    """Convert sandy batt_stage02_1 center disc to vibrant BW2 emerald-green grass matching battle.gif."""
    if len(png_bytes) < 33 or png_bytes[:8] != b"\x89PNG\r\n\x1a\n" or png_bytes[12:16] != b"IHDR":
        return png_bytes
    w, h, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", png_bytes[16:29])
    if bit_depth != 8 or color_type != 6 or interlace != 0 or w <= 0 or h <= 0:
        return png_bytes
    pos = 8
    idat = b""
    while pos + 12 <= len(png_bytes):
        ln, typ = struct.unpack(">I4s", png_bytes[pos:pos+8])
        if pos + 12 + ln > len(png_bytes):
            return png_bytes
        if typ == b"IDAT":
            idat += png_bytes[pos+8:pos+8+ln]
        elif typ == b"IEND":
            break
        pos += 12 + ln
    raw = zlib.decompress(idat)
    stride = 1 + w * 4
    if len(raw) < h * stride:
        return png_bytes
    out = bytearray(w * h * 4)
    for y in range(h):
        if raw[y * stride] != 0:
            return png_bytes
        row = raw[y*stride+1:(y+1)*stride]
        for x in range(w):
            r, g, b, a = row[x*4:x*4+4]
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            t = max(0.0, min(1.0, (lum - 0.40) / 0.48))
            nr = int(20 + t * 34)
            ng = int(138 + t * 80)
            nb = int(86 + t * 48)
            oi = (y * w + x) * 4
            out[oi:oi+4] = bytes((nr, ng, nb, a))
    return _png_encode_rgba(w, h, bytes(out))

def combine_bw2_arena(field_bmd: bytes, stage0_bmd: bytes, stage1_bmd: bytes, out_path: str, emerald_pads: bool = False):
    """Combine BW2 field + near circular pad (+5.449) + far circular pad (-12.718) into one GLB."""
    prims = []
    if field_bmd and field_bmd[:4] == b"BMD0":
        prims.extend(parse_bmd0_meshes(field_bmd, translate=(0.0, 0.0, 0.0)))
    pad_prims = []
    if stage0_bmd and stage0_bmd[:4] == b"BMD0":
        pad_prims.extend(parse_bmd0_meshes(stage0_bmd, translate=(0.0, 0.0, BW2_GROUND_NEAR_Z)))
    if stage1_bmd and stage1_bmd[:4] == b"BMD0":
        pad_prims.extend(parse_bmd0_meshes(stage1_bmd, translate=(0.0, 0.0, BW2_GROUND_FAR_Z)))
    if emerald_pads:
        seen_mats = set()
        for pr in pad_prims:
            mat = pr["mat"]
            if id(mat) in seen_mats:
                continue
            mn = mat["name"].lower()
            if ("stage02" in mn or "stone02" in mn) and mat.get("tex_png"):
                mat["tex_png"] = _recolor_grass_pad_png(mat["tex_png"])
                seen_mats.add(id(mat))
    prims.extend(pad_prims)
    return write_glb(prims, out_path)
