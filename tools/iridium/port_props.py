#!/usr/bin/env python3
"""Port & upgrade shared exterior Sinnoh building/prop textures to Gen 5 (Iridium BW2) style.

Reads Gen 5 architectural textures & palettes from /tmp/pokemon_iridium.nds (a/0/7/0)
and upgrades Platinum's 20 shared exterior prop_texture_set_*.nsbtx files while
strictly preserving every existing texture name, palette name, (width, height),
pixel format, and transparency flag (c0).

Idempotent: reads baseline Platinum .nsbtx files from `git show HEAD:<path>` when
available, so re-running never compounds palette transforms.

Usage:
  /home/sreddy9/.venvs/desmume39/bin/python tools/iridium/port_props.py
"""
import colorsys
import os
import struct
import subprocess
import sys
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
import nsbtx  # noqa: E402

IRIDIUM_ROM = "/tmp/pokemon_iridium.nds"

# All 20 exterior / shared building prop_texture_sets
EXTERIOR_SETS = [
    0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
    55, 56, 57, 59, 60, 69,
]


# ---------------------------------------------------------------------------
# Minimal NDS + NARC reader
# ---------------------------------------------------------------------------

def read_nds_file(rom_path, target_path):
    with open(rom_path, "rb") as f:
        hdr = f.read(0x200)
        fnt_off, fnt_sz, fat_off, fat_sz = struct.unpack_from("<4I", hdr, 0x40)
        f.seek(fnt_off)
        fnt = f.read(fnt_sz)
        f.seek(fat_off)
        fat = f.read(fat_sz)
        parts = [p for p in target_path.strip("/").split("/") if p]
        dir_id = 0xF000
        for dname in parts[:-1]:
            idx = dir_id & 0xFFF
            sub_off, first_id, _ = struct.unpack_from("<IHH", fnt, idx * 8)
            o = sub_off
            while True:
                t = fnt[o]
                o += 1
                assert t != 0, f"Dir {dname} not found"
                is_dir = (t & 0x80) != 0
                l = t & 0x7F
                name = fnt[o:o + l].decode("latin1")
                o += l
                if is_dir:
                    sid = struct.unpack_from("<H", fnt, o)[0]
                    o += 2
                    if name == dname:
                        dir_id = sid
                        break
        idx = dir_id & 0xFFF
        sub_off, first_id, _ = struct.unpack_from("<IHH", fnt, idx * 8)
        o = sub_off
        cur_id = first_id
        while True:
            t = fnt[o]
            o += 1
            assert t != 0, f"File {parts[-1]} not found"
            is_dir = (t & 0x80) != 0
            l = t & 0x7F
            name = fnt[o:o + l].decode("latin1")
            o += l
            if is_dir:
                o += 2
            else:
                if name == parts[-1]:
                    s, e = struct.unpack_from("<2I", fat, cur_id * 8)
                    f.seek(s)
                    return f.read(e - s)
                cur_id += 1


def parse_narc(data):
    btaf_sz, count = struct.unpack_from("<II", data, 20)
    entries = [struct.unpack_from("<II", data, 28 + i * 8) for i in range(count)]
    btnf_off = 16 + btaf_sz
    btnf_sz = struct.unpack_from("<I", data, btnf_off + 4)[0]
    base = btnf_off + btnf_sz + 8
    return [data[base + s:base + e] for s, e in entries]


def load_iridium_textures():
    ir7 = parse_narc(read_nds_file(IRIDIUM_ROM, "a/0/7/0"))
    cache = {}

    def get_tex(idx, name):
        if idx not in cache:
            p = nsbtx.parse(ir7[idx])
            pals = {pl["name"]: pl for pl in p["palettes"]}
            cache[idx] = (p["textures"], pals)
        texs, pals = cache[idx]
        tx = next(t for t in texs if t["name"] == name)
        pl = pals.get(name, pals.get(name + "_pl"))
        return tx, pl

    return get_tex


# ---------------------------------------------------------------------------
# Color & NSBTX encoding helpers
# ---------------------------------------------------------------------------

def clamp(v, lo=0, hi=255):
    return max(lo, min(hi, int(round(v))))


def rgb_to_bgr555(r, g, b):
    return (clamp(r) >> 3) | ((clamp(g) >> 3) << 5) | ((clamp(b) >> 3) << 10)


def tx_to_image(tx, pl):
    px, _ = nsbtx.decode(tx, pl["colors"] if pl else None)
    im = Image.new("RGBA", (tx["w"], tx["h"]))
    im.putdata([c for row in px for c in row])
    return im


def encode_paletted(im, fmt, c0, max_colors):
    """Quantize RGBA Image to exact DS paletted format (pltt4=2, pltt16=3, pltt256=4)."""
    w, h = im.size
    pixels = list(im.getdata())
    # Separate transparent vs opaque pixels
    opaque_coords = [i for i, (_, _, _, a) in enumerate(pixels) if not (c0 and a < 128)]
    if not opaque_coords:
        colors = [0] * max_colors
        data = bytes(nsbtx.texel_size(fmt, w, h))
        return data, colors

    slots = max_colors - (1 if c0 else 0)
    # Build RGB image of opaque pixels for Pillow quantization
    opp_im = Image.new("RGB", (len(opaque_coords), 1))
    opp_im.putdata([pixels[i][:3] for i in opaque_coords])
    q_im = opp_im.quantize(colors=slots, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal_raw = q_im.getpalette()[: slots * 3]
    q_idx = list(q_im.getdata())

    colors = [0] * max_colors
    offset = 1 if c0 else 0
    for j in range(len(pal_raw) // 3):
        colors[offset + j] = rgb_to_bgr555(pal_raw[3 * j], pal_raw[3 * j + 1], pal_raw[3 * j + 2])

    # Pack indices
    bpp = nsbtx.BPP[fmt]
    per = 8 // bpp
    out = bytearray(nsbtx.texel_size(fmt, w, h))
    idx_full = [0] * (w * h)
    for k, pi in enumerate(opaque_coords):
        idx_full[pi] = offset + q_idx[k]
    for i, val in enumerate(idx_full):
        out[i // per] |= (val & ((1 << bpp) - 1)) << ((i % per) * bpp)
    return bytes(out), colors


def transform_palette(colors, fn, c0=0):
    """Apply an RGB->RGB transform to every palette entry (skipping index 0 if c0)."""
    out = list(colors)
    start = 1 if c0 else 0
    for i in range(start, len(out)):
        r, g, b = nsbtx.rgb(out[i])
        nr, ng, nb = fn(r, g, b)
        out[i] = rgb_to_bgr555(nr, ng, nb)
    return out


# ---------------------------------------------------------------------------
# Gen 5 palette / pixel transforms
# ---------------------------------------------------------------------------

def gen5_contrast_rgb(r, g, b, contrast=1.12, sat_boost=1.08, cool_shadow=True):
    """Crisp Gen 5 BW2 tonal curve: slightly deeper shadows, cleaner highlights, richer midtones."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    # Gentle S-curve on value
    v2 = max(0.0, min(1.0, (v - 0.48) * contrast + 0.48))
    s2 = max(0.0, min(1.0, s * sat_boost))
    nr, ng, nb = colorsys.hsv_to_rgb(h, s2, v2)
    nr, ng, nb = nr * 255.0, ng * 255.0, nb * 255.0
    if cool_shadow and v < 0.42:
        # Subtle Gen 5 cool-slate shadow tint
        t = (0.42 - v) / 0.42
        nr -= 4.0 * t
        nb += 5.0 * t
    return nr, ng, nb


def pcloof_gen5(r, g, b):
    """Transform Platinum orange PokéCenter roof to Iridium's rich Gen 5 crimson-vermilion + crisp silver trim."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    # Orange-red roof shingles (hue ~ 0.0..0.10, sat > 0.35)
    if (h < 0.11 or h > 0.92) and s > 0.35:
        # Shift toward deeper Gen 5 crimson-red, boost contrast
        nh = 0.985 if h < 0.05 else 0.008
        ns = min(1.0, s * 1.08)
        nv = max(0.0, min(1.0, v * 0.92 - 0.03))
        rr, gg, bb = colorsys.hsv_to_rgb(nh, ns, nv)
        return rr * 255.0, gg * 255.0, bb * 255.0
    # Cyan/blue trim -> crisp cool slate-silver
    if 0.45 <= h <= 0.65 and s > 0.12:
        rr, gg, bb = colorsys.hsv_to_rgb(0.58, s * 0.55, min(1.0, v * 1.03))
        return rr * 255.0, gg * 255.0, bb * 255.0
    return gen5_contrast_rgb(r, g, b, contrast=1.15, sat_boost=1.05)


def pcwall_gen5(r, g, b):
    """Transform Platinum PokéCenter wall to Iridium's crisp slate-white siding + Gen 5 cyan-azure glass."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    # Glass door / window (cyan/blue)
    if 0.45 <= h <= 0.68 and s > 0.25:
        ns = min(1.0, s * 1.15)
        nv = max(0.0, min(1.0, (v - 0.45) * 1.18 + 0.45))
        rr, gg, bb = colorsys.hsv_to_rgb(0.555, ns, nv)
        return rr * 255.0, gg * 255.0, bb * 255.0
    # Neutral/warm wall -> cleaner cool-slate white
    if s < 0.25:
        nv = max(0.0, min(1.0, (v - 0.5) * 1.14 + 0.52))
        rr, gg, bb = colorsys.hsv_to_rgb(0.58, min(0.12, s * 0.6), nv)
        return rr * 255.0, gg * 255.0, bb * 255.0
    return gen5_contrast_rgb(r, g, b, contrast=1.12, sat_boost=1.08)


def fsloof_gen5(r, g, b):
    """Transform Platinum PokéMart roof to Iridium's rich Gen 5 royal-sapphire blue + crisp trim."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if 0.50 <= h <= 0.68 and s > 0.30:
        nh = 0.605
        ns = min(1.0, s * 1.12)
        nv = max(0.0, min(1.0, (v - 0.45) * 1.16 + 0.42))
        rr, gg, bb = colorsys.hsv_to_rgb(nh, ns, nv)
        return rr * 255.0, gg * 255.0, bb * 255.0
    return gen5_contrast_rgb(r, g, b, contrast=1.15, sat_boost=1.06)


def gym_gen5(r, g, b):
    """Upgrade Gym stone/wood/teal trim to Gen 5 crispness."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    # Green/teal panels -> richer Gen 5 emerald-teal
    if 0.30 <= h <= 0.48 and s > 0.20:
        rr, gg, bb = colorsys.hsv_to_rgb(0.43, min(1.0, s * 1.12), max(0.0, min(1.0, v * 0.96)))
        return rr * 255.0, gg * 255.0, bb * 255.0
    return gen5_contrast_rgb(r, g, b, contrast=1.14, sat_boost=1.06)


def gate_gen5(r, g, b):
    """Upgrade Route Gate brick/slate/glass to Gen 5 crispness."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if 0.48 <= h <= 0.65 and s > 0.25:
        # Crisp Gen 5 cyan-slate glass
        rr, gg, bb = colorsys.hsv_to_rgb(0.56, min(1.0, s * 1.12), max(0.0, min(1.0, (v - 0.5) * 1.18 + 0.5)))
        return rr * 255.0, gg * 255.0, bb * 255.0
    return gen5_contrast_rgb(r, g, b, contrast=1.15, sat_boost=1.06)


def building_gen5(r, g, b):
    """Crisp Gen 5 architectural polish for shared town houses & city buildings."""
    return gen5_contrast_rgb(r, g, b, contrast=1.14, sat_boost=1.08, cool_shadow=True)


def tint_image(im, target_hue, sat_scale=1.0, val_scale=1.0):
    out = Image.new("RGBA", im.size)
    px = []
    for r, g, b, a in im.getdata():
        if a < 128:
            px.append((0, 0, 0, 0))
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        # Preserve gold/yellow doorknob (h around 0.11..0.16, high v, high s)
        if 0.09 <= h <= 0.17 and v > 0.72 and s > 0.45:
            px.append((r, g, b, a))
        else:
            rr, gg, bb = colorsys.hsv_to_rgb(target_hue, min(1.0, s * sat_scale), min(1.0, v * val_scale))
            px.append((clamp(rr * 255), clamp(gg * 255), clamp(bb * 255), a))
    out.putdata(px)
    return out


# ---------------------------------------------------------------------------
# Main porting pipeline
# ---------------------------------------------------------------------------

def load_baseline(rel_path):
    """Read original file from git HEAD so re-runs are idempotent."""
    try:
        return subprocess.check_output(["git", "show", f"HEAD:{rel_path}"], cwd=ROOT, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        with open(os.path.join(ROOT, rel_path), "rb") as f:
            return f.read()


def main():
    get_ir = load_iridium_textures()

    # Preload Iridium source textures
    ir_h_mado, ir_h_mado_pl = get_ir(10, "h_mado")
    ir_c1_s03_b, ir_c1_s03_b_pl = get_ir(4, "c1_s03_b")
    ir_c1_s03_c, ir_c1_s03_c_pl = get_ir(4, "c1_s03_c")
    ir_gs_pc_b, ir_gs_pc_b_pl = get_ir(116, "gs_pc_b")
    ir_pc_door, ir_pc_door_pl = get_ir(116, "pc_door")
    ir_door_01, ir_door_01_pl = get_ir(17, "door_n_01")
    ir_door_02, ir_door_02_pl = get_ir(17, "door_n_02")
    ir_door_03, ir_door_03_pl = get_ir(17, "door_n_03")
    ir_hw_door1, ir_hw_door1_pl = get_ir(17, "hw_door1")

    im_door01 = tx_to_image(ir_door_01, ir_door_01_pl)
    im_door02 = tx_to_image(ir_door_02, ir_door_02_pl)
    im_door03 = tx_to_image(ir_door_03, ir_door_03_pl)
    im_hw_door1 = tx_to_image(ir_hw_door1, ir_hw_door1_pl)
    im_pc_door_32 = tx_to_image(ir_pc_door, ir_pc_door_pl).resize((32, 32), Image.NEAREST)

    # Derived door variants
    im_t2_door1 = tint_image(im_door02, 0.36, sat_scale=0.95, val_scale=1.02)
    im_t3_door1 = tint_image(im_door02, 0.11, sat_scale=1.05, val_scale=1.08)
    im_c1_door1 = tint_image(im_door01, 0.59, sat_scale=1.10, val_scale=0.96)
    im_c3_door1 = tint_image(im_door01, 0.61, sat_scale=1.15, val_scale=0.92)

    direct_ports = {
        "h_mado": (ir_h_mado, ir_h_mado_pl),
        "c1_s03_b": (ir_c1_s03_b, ir_c1_s03_b_pl),
        "c1_s03_c": (ir_c1_s03_c, ir_c1_s03_c_pl),
        "gym_door00": (ir_gs_pc_b, ir_gs_pc_b_pl),
    }

    door_images = {
        "t1_door1": im_hw_door1,
        "c4_door1": im_door01,
        "t2_door2": im_door03,
        "t2_door1": im_t2_door1,
        "t3_door1": im_t3_door1,
        "c1_door1": im_c1_door1,
        "c3_door1": im_c3_door1,
        "c5_door_s": im_pc_door_32,
    }

    palette_transforms = {
        "pcloof": pcloof_gen5,
        "pcwall": pcwall_gen5,
        "fsloof": fsloof_gen5,
        "gyma": gym_gen5,
        "gymb": gym_gen5,
        "gymc": gym_gen5,
        "gate_1": gate_gen5,
        "gate_2": gate_gen5,
        "gate_3": gate_gen5,
    }

    building_prefixes = (
        "t1_h", "t1_s", "t2_h", "t2_s", "t3_", "t4_", "t5_", "t6_",
        "c1_b", "c1_s", "c1_school", "c1_o", "c1_fun",
        "c2_", "c3_", "c4_h", "c4_s", "c5_", "c6_", "c7_", "c8_", "c9_", "c10_",
        "b_tower", "fact_", "pool_", "h_mado2", "nomose_gate",
    )

    total_tex_upgraded = 0
    for set_idx in EXTERIOR_SETS:
        rel_path = f"res/field/props/texture_sets/prop_texture_set_{set_idx:03d}.nsbtx"
        raw = load_baseline(rel_path)
        parsed = nsbtx.parse(raw)
        pal_map = {pl["name"]: pl for pl in parsed["palettes"]}
        upgraded_names = []

        for tx in parsed["textures"]:
            tname = tx["name"]
            pname = tname if tname in pal_map else (tname + "_pl" if tname + "_pl" in pal_map else None)
            if pname is None:
                continue
            pl = pal_map[pname]

            if tname in direct_ports:
                src_tx, src_pl = direct_ports[tname]
                if (src_tx["w"], src_tx["h"], src_tx["fmt"]) == (tx["w"], tx["h"], tx["fmt"]):
                    tx["data"] = src_tx["data"]
                    pl["colors"] = list(src_pl["colors"])
                    pl.pop("data", None)
                    upgraded_names.append(tname)
            elif tname in door_images:
                im = door_images[tname]
                if im.size == (tx["w"], tx["h"]) and tx["fmt"] in (2, 3, 4):
                    max_c = 1 << nsbtx.BPP[tx["fmt"]]
                    data, colors = encode_paletted(im, tx["fmt"], tx["c0"], max_c)
                    tx["data"] = data
                    pl["colors"] = colors
                    pl.pop("data", None)
                    upgraded_names.append(tname)
            elif tname in palette_transforms:
                pl["colors"] = transform_palette(pl["colors"], palette_transforms[tname], c0=tx["c0"])
                pl.pop("data", None)
                upgraded_names.append(tname)
            elif any(tname.startswith(pref) for pref in building_prefixes):
                pl["colors"] = transform_palette(pl["colors"], building_gen5, c0=tx["c0"])
                pl.pop("data", None)
                upgraded_names.append(tname)

        rebuilt = nsbtx.build(parsed["textures"], parsed["palettes"], pal_flag=parsed["header"]["pal_flag"])
        with open(os.path.join(ROOT, rel_path), "wb") as f:
            f.write(rebuilt)
        total_tex_upgraded += len(upgraded_names)
        print(f"Upgraded {rel_path}: {len(upgraded_names)}/{len(parsed['textures'])} textures")

    print(f"\nDone! Upgraded {total_tex_upgraded} texture entries across {len(EXTERIOR_SETS)} exterior prop_texture_sets.")


if __name__ == "__main__":
    main()
