#!/usr/bin/env python3
"""Dump NSBTX/NSBMD texture dictionary names used by the field renderer.

The HD-2D remaster renderer learns every uploaded 3D texture's TEX0 dictionary
name (SIM_TexPack_RegisterVramName, sanitized by TexPack::SanitizeName). This
tool lists those names so material rules (fx_remaster_materials.inc) can be
keyed off real texture names.

Sources scanned:
  map    res/field/mapmodels/texture_sets/*.nsbtx      (area map texture sets)
  mapmdl res/field/mapmodels/data/map_data_*.bin        (embedded NSBMD: texture
                                                         names each map's model
                                                         binds, via MDL0 tex->mat)
  prop   res/field/props/texture_sets/*.nsbtx          (area building/prop sets)
         res/field/props/models/*.nsbmd                (prop model bindings)
         res/field/props/animations/*.nsbtp|*.nsbta    (prop texture anims)
  fx     res/graphics/field_effects/*, res/prebuilt/data/*.nsbtx, fldtanime.narc
  obj    build_macos/res/graphics/field_sprites/field_sprites.narc.p/*.nsbtx
         (overworld billboards; built artefacts, read only if present)

Usage:
  dump_tex_names.py [--json out.json] [--png DIR] [--png-filter REGEX]
                    [--maps] [--anims]
"""

import argparse
import glob
import json
import os
import re
import struct
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))


def sanitize(raw):
    """Mirror of SIM::Render::TexPack::SanitizeName (fx_texpack.cpp)."""
    out = []
    for b in raw[:16]:
        if b == 0:
            break
        c = chr(b)
        if c.isascii() and (c.isalnum() or c in '_-.'):
            out.append(c)
    s = ''.join(out)
    if not s or s in ('.', '..') or '..' in s:
        return ''
    return s


# --------------------------------------------------------------------------
# G3D container parsing
# --------------------------------------------------------------------------

def u8(d, o):
    return d[o]


def u16(d, o):
    return struct.unpack_from('<H', d, o)[0]


def u32(d, o):
    return struct.unpack_from('<I', d, o)[0]


def parse_dict(d, o):
    """NNSG3dResDict at offset o. Returns list of (name_bytes, data_bytes)."""
    num = d[o + 1]
    ofs_entry = u16(d, o + 6)
    e = o + ofs_entry
    size_unit = u16(d, e)
    ofs_name = u16(d, e + 2)
    out = []
    for i in range(num):
        data = d[e + 4 + i * size_unit:e + 4 + (i + 1) * size_unit]
        name = d[e + ofs_name + i * 16:e + ofs_name + (i + 1) * 16]
        out.append((bytes(name), bytes(data)))
    return out


def raw_name(b):
    return b.split(b'\0')[0].decode('latin-1')


class Tex:
    def __init__(self, name, param, blk, fmt, w, h, c0, off):
        self.name = name
        self.param = param
        self.fmt = fmt
        self.w = w
        self.h = h
        self.c0 = c0
        self.off = off


def parse_tex0(d, b):
    """TEX0 block at offset b. Returns dict with textures/palettes/raw info."""
    tex_size = u16(d, b + 0x0C) << 3
    tex_dict = u16(d, b + 0x0E)
    tex_ofs = u32(d, b + 0x14)
    t4_size = u16(d, b + 0x1C) << 3
    t4_ofs = u32(d, b + 0x24)
    t4_idx = u32(d, b + 0x28)
    pl_size = u16(d, b + 0x30) << 3
    pl_dict = u16(d, b + 0x34)
    pl_ofs = u32(d, b + 0x38)
    texs = []
    for nm, data in parse_dict(d, b + tex_dict):
        param = u32(data, 0)
        texs.append({
            'name': nm, 'param': param,
            'fmt': (param >> 26) & 7,
            'w': 8 << ((param >> 20) & 7),
            'h': 8 << ((param >> 23) & 7),
            'c0': (param >> 29) & 1,
            'off': (param & 0xFFFF) << 3,
        })
    pals = []
    if pl_dict:
        for nm, data in parse_dict(d, b + pl_dict):
            pals.append({'name': nm, 'off': u16(data, 0) << 3})
    return {
        'd': d, 'b': b, 'textures': texs, 'palettes': pals,
        'tex_ofs': b + tex_ofs, 'tex_size': tex_size,
        't4_ofs': b + t4_ofs, 't4_idx': b + t4_idx, 't4_size': t4_size,
        'pl_ofs': b + pl_ofs, 'pl_size': pl_size,
    }


TEX_PAL = {}  # texture name -> palette name, learned from model material bindings


def parse_mdl0(d, b):
    """MDL0 block. Returns list of (model_name, {tex_name: [mat_names]})."""
    models = []
    for nm, data in parse_dict(d, b + 8):
        mo = b + u32(data, 0)
        ofs_mat = u32(d, mo + 8)
        mat = mo + ofs_mat
        ofs_t2m = u16(d, mat)
        matdict = parse_dict(d, mat + 4)
        matnames = [raw_name(n) for n, _ in matdict]
        ofs_p2m = u16(d, mat + 2)
        t2m = {}
        mat_tex = {}
        if ofs_t2m:
            for tn, tdata in parse_dict(d, mat + ofs_t2m):
                ofs = u16(tdata, 0)
                num = tdata[2]
                idxs = [d[mat + ofs + k] for k in range(num)]
                t2m[raw_name(tn)] = [matnames[i] for i in idxs if i < len(matnames)]
                for i in idxs:
                    mat_tex[i] = raw_name(tn)
        if ofs_p2m:
            for pn, pdata in parse_dict(d, mat + ofs_p2m):
                ofs = u16(pdata, 0)
                num = pdata[2]
                for k in range(num):
                    i = d[mat + ofs + k]
                    if i in mat_tex:
                        TEX_PAL.setdefault(mat_tex[i], raw_name(pn))
        models.append((raw_name(nm), t2m, matnames))
    return models


def parse_pat0(d, b):
    """Texture-pattern anim block (NSBTP). Returns [(anim, [mats], [texnames], [pltnames])]."""
    out = []
    for nm, data in parse_dict(d, b + 8):
        a = b + u32(data, 0)
        num_tex = d[a + 6]
        num_pl = d[a + 7]
        ofs_tex = u16(d, a + 8)
        ofs_pl = u16(d, a + 10)
        mats = [raw_name(n) for n, _ in parse_dict(d, a + 12)]
        texn = [raw_name(d[a + ofs_tex + i * 16:a + ofs_tex + i * 16 + 16]) for i in range(num_tex)]
        pln = [raw_name(d[a + ofs_pl + i * 16:a + ofs_pl + i * 16 + 16]) for i in range(num_pl)]
        out.append((raw_name(nm), mats, texn, pln))
    return out


def parse_srt0(d, b):
    """Texture SRT anim block (NSBTA). Returns [(anim, [mats])]."""
    out = []
    for nm, data in parse_dict(d, b + 8):
        a = b + u32(data, 0)
        mats = [raw_name(n) for n, _ in parse_dict(d, a + 8)]
        out.append((raw_name(nm), mats))
    return out


G3D_MAGICS = (b'BTX0', b'BMD0', b'BTP0', b'BTA0')


def parse_g3d(d, o=0):
    """Parse one G3D file at offset o. Returns dict of block-kind -> parsed."""
    res = {'tex0': None, 'mdl0': [], 'pat0': [], 'srt0': []}
    nblocks = u16(d, o + 0x0E)
    for i in range(nblocks):
        bo = o + u32(d, o + 0x10 + 4 * i)
        kind = d[bo:bo + 4]
        try:
            if kind == b'TEX0':
                res['tex0'] = parse_tex0(d, bo)
            elif kind == b'MDL0':
                res['mdl0'] = parse_mdl0(d, bo)
            elif kind == b'PAT0':
                res['pat0'] = parse_pat0(d, bo)
            elif kind == b'SRT0':
                res['srt0'] = parse_srt0(d, bo)
        except (struct.error, IndexError):
            pass
    return res


def find_g3d(d):
    """Find every embedded G3D file (magic + 0xFEFF BOM)."""
    found = []
    for m in G3D_MAGICS:
        start = 0
        while True:
            i = d.find(m, start)
            if i < 0:
                break
            if d[i + 4:i + 6] == b'\xff\xfe':
                found.append(i)
            start = i + 1
    return sorted(found)


def narc_members(d):
    """Return list of member byte strings for a NARC file."""
    if d[:4] != b'NARC':
        return []
    o = u16(d, 0x0C)
    assert d[o:o + 4] == b'BTAF'
    fat_size = u32(d, o + 4)
    n = u16(d, o + 8)
    fat = [(u32(d, o + 12 + 8 * i), u32(d, o + 16 + 8 * i)) for i in range(n)]
    o += fat_size
    o += u32(d, o + 4)  # BTNF
    gmif = o + 8
    return [d[gmif + s:gmif + e] for s, e in fat]


# --------------------------------------------------------------------------
# Texture decoding (for visual checks)
# --------------------------------------------------------------------------

def bgr555(c):
    r = (c & 31) << 3
    g = ((c >> 5) & 31) << 3
    b = ((c >> 10) & 31) << 3
    return (r | r >> 5, g | g >> 5, b | b >> 5)


def pal_colors(tex0, off, n):
    d = tex0['d']
    base = tex0['pl_ofs'] + off
    cols = []
    for i in range(n):
        p = base + 2 * i
        cols.append(bgr555(u16(d, p)) if p + 2 <= len(d) else (255, 0, 255))
    return cols


def pick_palette(tex0, t):
    pals = tex0['palettes']
    if not pals:
        return None
    by = {raw_name(p['name']): p for p in pals}
    n = raw_name(t['name'])
    if TEX_PAL.get(n) in by:
        return by[TEX_PAL[n]]
    for cand in (n + '_pl', n[:13] + '_pl', n + '_p', n):
        if cand in by:
            return by[cand]
    # common: palette name prefix match
    for k, p in by.items():
        if k.startswith(n) or n.startswith(k.replace('_pl', '')):
            return p
    return pals[0]


def decode(tex0, t):
    """Return list of RGBA tuples (w*h) or None."""
    d = tex0['d']
    w, h, fmt = t['w'], t['h'], t['fmt']
    pal = pick_palette(tex0, t)
    poff = pal['off'] if pal else 0
    px = []
    if fmt in (2, 3, 4):
        bpp = {2: 2, 3: 4, 4: 8}[fmt]
        cols = pal_colors(tex0, poff, 1 << bpp)
        base = tex0['tex_ofs'] + t['off']
        for i in range(w * h):
            bit = i * bpp
            byte = d[base + bit // 8] if base + bit // 8 < len(d) else 0
            idx = (byte >> (bit % 8)) & ((1 << bpp) - 1)
            a = 0 if (t['c0'] and idx == 0) else 255
            px.append(cols[idx] + (a,))
    elif fmt in (1, 6):
        ibits = 5 if fmt == 1 else 3
        cols = pal_colors(tex0, poff, 1 << ibits)
        base = tex0['tex_ofs'] + t['off']
        for i in range(w * h):
            v = d[base + i] if base + i < len(d) else 0
            idx = v & ((1 << ibits) - 1)
            al = v >> ibits
            a = (al * 255) // ((1 << (8 - ibits)) - 1)
            px.append(cols[idx] + (a,))
    elif fmt == 7:
        base = tex0['tex_ofs'] + t['off']
        for i in range(w * h):
            c = u16(d, base + 2 * i)
            px.append(bgr555(c) + (255 if c & 0x8000 else 0,))
    elif fmt == 5:
        px = [(0, 0, 0, 0)] * (w * h)
        tb = tex0['t4_ofs'] + t['off']
        ib = tex0['t4_idx'] + t['off'] // 2
        bw = w // 4
        for blk in range(bw * (h // 4)):
            texels = u32(d, tb + 4 * blk)
            pi = u16(d, ib + 2 * blk)
            mode = pi >> 14
            pa = poff + ((pi & 0x3FFF) << 2)
            c = pal_colors(tex0, pa, 4)
            if mode == 0:
                cs = [c[0], c[1], c[2], None]
            elif mode == 1:
                mid = tuple((c[0][k] + c[1][k]) // 2 for k in range(3))
                cs = [c[0], c[1], mid, None]
            elif mode == 2:
                cs = c
            else:
                m1 = tuple((c[0][k] * 5 + c[1][k] * 3) // 8 for k in range(3))
                m2 = tuple((c[0][k] * 3 + c[1][k] * 5) // 8 for k in range(3))
                cs = [c[0], c[1], m1, m2]
            bx, by = (blk % bw) * 4, (blk // bw) * 4
            for k in range(16):
                ci = (texels >> (2 * k)) & 3
                col = cs[ci]
                px[(by + k // 4) * w + bx + k % 4] = (col + (255,)) if col else (0, 0, 0, 0)
    else:
        return None
    return px


def write_png(path, w, h, px, scale=4):
    rows = []
    for y in range(h):
        row = bytearray([0])
        line = bytearray()
        for x in range(w):
            line += bytes(px[y * w + x]) * scale
        row += line
        rows.extend([bytes(row)] * scale)
    raw = b''.join(rows)

    def chunk(t, data):
        c = struct.pack('>I', len(data)) + t + data
        return c + struct.pack('>I', zlib.crc32(t + data) & 0xFFFFFFFF)

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', w * scale, h * scale, 8, 6, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(raw, 9))
    png += chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(png)


# --------------------------------------------------------------------------
# Map -> texture set mapping
# --------------------------------------------------------------------------

def load_map_index():
    """Returns (texset_num -> [map dirs], mapdata_num -> map dir, propset -> [map dirs])."""
    maps_dir = os.path.join(ROOT, 'res/field/maps')
    hdrs = {}
    for hp in glob.glob(os.path.join(maps_dir, '*/header.json')):
        name = os.path.basename(os.path.dirname(hp))
        try:
            hdrs[name] = json.load(open(hp))
        except ValueError:
            pass
    area = {}
    for ap in glob.glob(os.path.join(ROOT, 'res/field/area_data/area_data_*.json')):
        k = os.path.splitext(os.path.basename(ap))[0]
        area[k] = json.load(open(ap))
    texset_maps, propset_maps = {}, {}
    for name, h in hdrs.items():
        a = area.get(h.get('areaData'))
        if not a:
            continue
        ts = int(a['mapTextureSet'].rsplit('_', 1)[1])
        ps = int(a['mapPropSet'].rsplit('_', 1)[1])
        texset_maps.setdefault(ts, []).append(name)
        propset_maps.setdefault(ps, []).append(name)
    # map_data -> map dir via groups.json
    mapdata_map = {}
    groups = json.load(open(os.path.join(maps_dir, 'groups.json')))
    by_group = {}
    for name, h in hdrs.items():
        by_group.setdefault(h.get('mapGroup'), []).append(name)
    for g in groups:
        for y, row in enumerate(g['maps']):
            for x, m in enumerate(row):
                if not m.startswith('MAP_') or m == 'MAP_NONE':
                    continue
                try:
                    num = int(m[4:])
                except ValueError:
                    continue
                owner = None
                if g.get('headers'):
                    hid = g['headers'][y][x]
                    if hid.startswith('MAP_HEADER_') and hid != 'MAP_HEADER_EVERYWHERE':
                        owner = hid[len('MAP_HEADER_'):].lower()
                if owner is None:
                    cands = by_group.get(g['id'], [])
                    owner = cands[0] if cands else g['id']
                mapdata_map.setdefault(num, set()).add(owner)
    return texset_maps, mapdata_map, propset_maps


# --------------------------------------------------------------------------

def scan(args):
    names = {}      # sanitized name -> {'files': set, 'kind': set, 'fmt': set, 'size': set}
    palettes = set()
    maps_using = {}  # name -> set(map dirs) (from map model bindings)
    anims = []      # (file, kind, anim, mats, texnames)
    texsets = {}    # src label -> tex0
    texset_maps, mapdata_map, propset_maps = load_map_index()

    def add(name_raw, src, kind, t=None):
        s = sanitize(name_raw.encode('latin-1') if isinstance(name_raw, str) else name_raw)
        if not s:
            return
        e = names.setdefault(s, {'files': set(), 'kind': set(), 'fmt': set(), 'size': set()})
        e['files'].add(src)
        e['kind'].add(kind)
        if t:
            e['fmt'].add(t['fmt'])
            e['size'].add('%dx%d' % (t['w'], t['h']))

    def handle_file(path, kind, label=None, data=None):
        d = data if data is not None else open(path, 'rb').read()
        label = label or os.path.relpath(path, ROOT)
        for o in find_g3d(d):
            g = parse_g3d(d, o)
            if g['tex0']:
                texsets[label + ('' if o == 0 else '@%x' % o)] = g['tex0']
                for t in g['tex0']['textures']:
                    add(t['name'], label, kind, t)
                for p in g['tex0']['palettes']:
                    palettes.add(sanitize(p['name']))
            for mname, t2m, _ in g['mdl0']:
                for tn in t2m:
                    add(tn, label, kind + '-bind')
            for an, mats, tn, pn in g['pat0']:
                anims.append((label, 'nsbtp', an, mats, tn))
                for n in tn:
                    add(n, label, kind + '-pat')
            for an, mats in g['srt0']:
                anims.append((label, 'nsbta', an, mats, []))
        return d

    # map texture sets
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/field/mapmodels/texture_sets/*.nsbtx'))):
        handle_file(p, 'map')
    # map models
    mat2tex = {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/field/mapmodels/data/map_data_*.bin'))):
        d = open(p, 'rb').read()
        num = int(re.search(r'(\d+)\.bin$', p).group(1))
        for o in find_g3d(d):
            g = parse_g3d(d, o)
            for mname, t2m, _ in g['mdl0']:
                for tn, mats in t2m.items():
                    s = sanitize(tn.encode('latin-1'))
                    add(tn, os.path.relpath(p, ROOT), 'mapmdl-bind')
                    for m in mapdata_map.get(num, {'?map_data_%03d' % num}):
                        maps_using.setdefault(s, set()).add(m)
                    for m in mats:
                        mat2tex.setdefault(m, set()).add(s)
            if g['tex0']:
                for t in g['tex0']['textures']:
                    add(t['name'], os.path.relpath(p, ROOT), 'mapmdl-embedded', t)
    # props
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/field/props/texture_sets/*.nsbtx'))):
        handle_file(p, 'prop')
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/field/props/models/*.nsbmd'))):
        d = open(p, 'rb').read()
        for o in find_g3d(d):
            g = parse_g3d(d, o)
            for mname, t2m, _ in g['mdl0']:
                for tn, mats in t2m.items():
                    add(tn, os.path.relpath(p, ROOT), 'prop-bind')
                    for m in mats:
                        mat2tex.setdefault(m, set()).add(sanitize(tn.encode('latin-1')))
            if g['tex0']:
                lab = os.path.relpath(p, ROOT)
                texsets[lab] = g['tex0']
                for t in g['tex0']['textures']:
                    add(t['name'], lab, 'prop-embedded', t)
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/field/props/animations/*.nsbt[pa]'))):
        handle_file(p, 'propanim')
    # field effects / prebuilt
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/graphics/field_effects/*'))):
        if p.endswith(('.nsbtx', '.nsbmd', '.nsbtp', '.nsbta', '.bin')):
            handle_file(p, 'fx')
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/prebuilt/data/*.nsb*'))):
        handle_file(p, 'prebuilt')
    for p in sorted(glob.glob(os.path.join(ROOT, 'build_macos/res/graphics/field_sprites/field_sprites.narc.p/*.nsb*'))):
        handle_file(p, 'obj')
    for p in sorted(glob.glob(os.path.join(ROOT, 'build_macos/res/field/props/models/prop_models.narc.p/*.nsbmd')))[:0]:
        handle_file(p, 'prop')
    # field texture animation (fldtanime.narc): names whose texel data is swapped per frame
    fldt = []
    fp = os.path.join(ROOT, 'res/prebuilt/data/fldtanime.narc')
    if os.path.exists(fp):
        mem = narc_members(open(fp, 'rb').read())
        if mem:
            h = mem[0]
            cnt = u32(h, 0)
            for i in range(cnt):
                fldt.append(raw_name(h[4 + i * 52:4 + i * 52 + 16]))
        for i, m in enumerate(mem[1:]):
            for o in find_g3d(m):
                g = parse_g3d(m, o)
                if g['tex0']:
                    lab = 'fldtanime.narc[%d]' % (i + 1)
                    texsets[lab] = g['tex0']
                    for t in g['tex0']['textures']:
                        add(t['name'], lab, 'fldtanime', t)
    # Other narcs the field loads 3D textures from
    for p in sorted(glob.glob(os.path.join(ROOT, 'res/prebuilt/data/*.narc'))):
        if os.path.basename(p) == 'fldtanime.narc':
            continue
        for i, m in enumerate(narc_members(open(p, 'rb').read())):
            if m[:4] in G3D_MAGICS:
                handle_file(None, 'narc', '%s[%d]' % (os.path.relpath(p, ROOT), i), m)

    # resolve SRT/PAT material names -> texture names
    anim_tex = []
    for lab, kind, an, mats, tn in anims:
        texs = set(tn)
        for m in mats:
            texs |= mat2tex.get(m, set()) or {m}
        anim_tex.append((lab, kind, an, sorted(mats), sorted(texs)))

    return {
        'names': names, 'palettes': palettes, 'maps_using': maps_using,
        'anims': anim_tex, 'fldtanime': fldt, 'texsets': texsets,
        'texset_maps': texset_maps, 'propset_maps': propset_maps,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--json', help='write full results as JSON')
    ap.add_argument('--png', help='decode textures to PNGs in this directory')
    ap.add_argument('--png-filter', default='.', help='regex on texture name for --png')
    ap.add_argument('--maps', action='store_true', help='list maps per name')
    ap.add_argument('--anims', action='store_true', help='list texture animations')
    ap.add_argument('--texset', help='only list names from sources matching this regex')
    args = ap.parse_args()
    r = scan(args)

    texset_re = re.compile(args.texset) if args.texset else None
    for n in sorted(r['names'], key=str.lower):
        e = r['names'][n]
        files = sorted(e['files'])
        if texset_re and not any(texset_re.search(f) for f in files):
            continue
        short = [re.sub(r'.*/', '', f).replace('map_texture_set_', 'mts').replace('prop_texture_set_', 'pts')
                 .replace('.nsbtx', '').replace('map_data_', 'md').replace('.bin', '') for f in files]
        line = '%-16s %-28s fmt=%s n=%d %s' % (
            n, ','.join(sorted(e['kind'])), ''.join(str(x) for x in sorted(e['fmt'])),
            len(files), ' '.join(short[:12]) + (' ...' if len(short) > 12 else ''))
        if args.maps and n in r['maps_using']:
            line += '\n    maps: ' + ' '.join(sorted(r['maps_using'][n]))
        print(line)

    if args.anims:
        print('\n# fldtanime.narc (field texel-swap animations):', ' '.join(r['fldtanime']))
        for lab, kind, an, mats, texs in r['anims']:
            print('# %s %s %s mats=%s tex=%s' % (kind, os.path.basename(lab), an, ','.join(mats), ','.join(texs)))

    if args.png:
        os.makedirs(args.png, exist_ok=True)
        rx = re.compile(args.png_filter)
        done = set()
        for lab, tex0 in r['texsets'].items():
            for t in tex0['textures']:
                n = sanitize(t['name'])
                if not n or not rx.search(n) or n in done:
                    continue
                try:
                    px = decode(tex0, t)
                except (struct.error, IndexError):
                    px = None
                if px:
                    done.add(n)
                    write_png(os.path.join(args.png, n + '.png'), t['w'], t['h'], px)
        print('# wrote %d PNGs to %s' % (len(done), args.png), file=sys.stderr)

    if args.json:
        out = {
            'names': {n: {k: sorted(v) for k, v in e.items()} for n, e in r['names'].items()},
            'palettes': sorted(r['palettes']),
            'maps_using': {n: sorted(v) for n, v in r['maps_using'].items()},
            'anims': r['anims'], 'fldtanime': r['fldtanime'],
            'texset_maps': {str(k): sorted(v) for k, v in r['texset_maps'].items()},
            'propset_maps': {str(k): sorted(v) for k, v in r['propset_maps'].items()},
        }
        with open(args.json, 'w') as f:
            json.dump(out, f, indent=1, sort_keys=True)


if __name__ == '__main__':
    main()
