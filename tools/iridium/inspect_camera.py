#!/usr/bin/env python3
"""Inspect Pokemon Iridium vs stock HeartGold camera parameters and related overlays/NARCs."""

import os
import struct
import sys


def read_nds_info(rom_bytes):
    (
        arm9_off,
        arm9_entry,
        arm9_ram,
        arm9_size,
        arm7_off,
        arm7_entry,
        arm7_ram,
        arm7_size,
        fnt_off,
        fnt_size,
        fat_off,
        fat_size,
        ov9_off,
        ov9_size,
        ov7_off,
        ov7_size,
    ) = struct.unpack_from("<16I", rom_bytes, 0x20)
    return {
        "arm9_off": arm9_off,
        "arm9_ram": arm9_ram,
        "arm9_size": arm9_size,
        "fnt_off": fnt_off,
        "fnt_size": fnt_size,
        "fat_off": fat_off,
        "fat_size": fat_size,
        "ov9_off": ov9_off,
        "ov9_size": ov9_size,
    }


def parse_fat(rom_bytes, info):
    num_files = info["fat_size"] // 8
    fat = []
    for i in range(num_files):
        start, end = struct.unpack_from("<2I", rom_bytes, info["fat_off"] + i * 8)
        fat.append((start, end))
    return fat


def parse_fnt(rom_bytes, info):
    """Return dict: path -> file_id."""
    fnt_off = info["fnt_off"]
    files = {}

    def walk_dir(dir_id, prefix):
        idx = dir_id & 0xFFF
        entry_off, first_file_id, _parent = struct.unpack_from("<IHH", rom_bytes, fnt_off + idx * 8)
        pos = fnt_off + entry_off
        file_id = first_file_id
        while True:
            t = rom_bytes[pos]
            pos += 1
            if t == 0:
                break
            is_dir = bool(t & 0x80)
            name_len = t & 0x7F
            name = rom_bytes[pos : pos + name_len].decode("ascii", errors="replace")
            pos += name_len
            if is_dir:
                sub_id = struct.unpack_from("<H", rom_bytes, pos)[0]
                pos += 2
                walk_dir(sub_id, f"{prefix}{name}/")
            else:
                files[f"{prefix}{name}"] = file_id
                file_id += 1

    walk_dir(0xF000, "")
    return files


def parse_overlays(rom_bytes, info):
    ov9_off = info["ov9_off"]
    count = info["ov9_size"] // 32
    overlays = []
    for i in range(count):
        ov_id, ram_addr, ram_size, bss_size, sinit_start, sinit_end, file_id, reserved = struct.unpack_from(
            "<8I", rom_bytes, ov9_off + i * 32
        )
        comp_size = reserved & 0x00FFFFFF
        flags = (reserved >> 24) & 0xFF
        overlays.append(
            {
                "id": ov_id,
                "ram_addr": ram_addr,
                "ram_size": ram_size,
                "file_id": file_id,
                "comp_size": comp_size,
                "compressed": bool(flags & 1),
            }
        )
    return overlays


def blz_decompress(data):
    """Decompress Nintendo DS BLZ (backwards LZ77) data."""
    if len(data) < 8:
        return data, False
    comp_info, extra_size = struct.unpack_from("<2I", data, len(data) - 8)
    header_size = (comp_info >> 24) & 0xFF
    enc_size = comp_info & 0x00FFFFFF
    if header_size < 8 or header_size > 16 or enc_size == 0 or enc_size > len(data) or extra_size == 0:
        return data, False
    if extra_size > 32 * 1024 * 1024:
        return data, False

    out_len = len(data) + extra_size
    out = bytearray(out_len)
    keep_len = len(data) - enc_size
    out[:keep_len] = data[:keep_len]

    src = len(data) - header_size
    dst = out_len
    comp_start = keep_len

    try:
        while src > comp_start:
            src -= 1
            flags = data[src]
            for bit in range(8):
                if src <= comp_start:
                    break
                if flags & 0x80:
                    src -= 2
                    if src < comp_start:
                        raise ValueError("BLZ truncated match")
                    b1 = data[src + 1]
                    b2 = data[src]
                    length = ((b1 >> 4) & 0x0F) + 3
                    disp = (((b1 & 0x0F) << 8) | b2) + 3
                    for _ in range(length):
                        dst -= 1
                        if dst < 0 or dst + disp >= out_len:
                            raise ValueError("BLZ out of range")
                        out[dst] = out[dst + disp]
                else:
                    src -= 1
                    dst -= 1
                    if dst < 0:
                        raise ValueError("BLZ literal out of range")
                    out[dst] = data[src]
                flags = (flags << 1) & 0xFF
    except ValueError:
        return data, False

    return bytes(out), True


def decompress_arm9(rom_bytes, info):
    arm9 = rom_bytes[info["arm9_off"] : info["arm9_off"] + info["arm9_size"]]
    # Find _start_ModuleParams footer in arm9 (signature: 0xDEC00621 0x00000000 ...)
    # Or try BLZ directly on the slice up to the module params end.
    sig = b"\x21\x06\xc0\xde"
    idx = arm9.find(sig)
    if idx != -1 and idx >= 0x1C:
        comp_end_ram = struct.unpack_from("<I", arm9, idx - 0x08)[0]
        comp_end_off = comp_end_ram - info["arm9_ram"]
        if 0 < comp_end_off <= len(arm9):
            decomp, ok = blz_decompress(arm9[:comp_end_off])
            if ok:
                return decomp + arm9[comp_end_off:], True
    decomp, ok = blz_decompress(arm9)
    return decomp, ok


def get_file_bytes(rom_bytes, fat, file_id):
    s, e = fat[file_id]
    return rom_bytes[s:e]


def unpack_hgss_camera_entry(buf, offset):
    dist, px, py, pz, unk, proj, _pad, fov, near, far, ox, oy, oz = struct.unpack_from(
        "<i4HBBH5i", buf, offset
    )
    return {
        "distance_raw": dist,
        "distance": dist / 4096.0,
        "pitch_raw": px,
        "pitch_deg": struct.unpack("<h", struct.pack("<H", px))[0] * 360.0 / 65536.0,
        "yaw_raw": py,
        "yaw_deg": struct.unpack("<h", struct.pack("<H", py))[0] * 360.0 / 65536.0,
        "roll_raw": pz,
        "roll_deg": struct.unpack("<h", struct.pack("<H", pz))[0] * 360.0 / 65536.0,
        "unk": unk,
        "projection": proj,
        "fov_raw": fov,
        "fov_deg": fov * 360.0 / 65536.0,
        "near": near / 4096.0,
        "far": far / 4096.0,
        "offset_x": ox / 4096.0,
        "offset_y": oy / 4096.0,
        "offset_z": oz / 4096.0,
    }


def looks_like_hgss_camera_entry(buf, offset):
    if offset + 36 > len(buf):
        return False
    dist, px, py, pz, unk, proj, pad, fov, near, far, ox, oy, oz = struct.unpack_from(
        "<i4HBBH5i", buf, offset
    )
    if proj not in (0, 1) or pad != 0:
        return False
    dist_f = dist / 4096.0
    if not (50.0 <= dist_f <= 3000.0):
        return False
    pitch_deg = struct.unpack("<h", struct.pack("<H", px))[0] * 360.0 / 65536.0
    if not (-89.0 <= pitch_deg <= 10.0):
        return False
    fov_deg = fov * 360.0 / 65536.0
    if not (2.0 <= fov_deg <= 45.0):
        return False
    near_f = near / 4096.0
    far_f = far / 4096.0
    if not (1.0 <= near_f <= 500.0 and near_f < far_f <= 5000.0):
        return False
    return True


def find_camera_tables(buf, min_run=4):
    tables = []
    i = 0
    while i + 36 <= len(buf):
        if looks_like_hgss_camera_entry(buf, i):
            run = 1
            while i + (run + 1) * 36 <= len(buf) and looks_like_hgss_camera_entry(buf, i + run * 36):
                run += 1
            if run >= min_run:
                tables.append((i, run))
            i += run * 36
        else:
            i += 4
    return tables


def parse_narc(data):
    """Return list of member byte slices from a NARC archive."""
    if data[:4] != b"NARC":
        return None
    pos = 16
    btaf_entries = []
    gmif_off = 0
    while pos < len(data):
        magic = data[pos : pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        if magic == b"BTAF":
            count = struct.unpack_from("<H", data, pos + 8)[0]
            for i in range(count):
                s, e = struct.unpack_from("<2I", data, pos + 12 + i * 8)
                btaf_entries.append((s, e))
        elif magic == b"GMIF":
            gmif_off = pos + 8
        pos += size
    return [data[gmif_off + s : gmif_off + e] for s, e in btaf_entries]


def main():
    hg_path = "/tmp/heartGold.nds"
    ir_path = "/tmp/pokemon_iridium.nds"
    with open(hg_path, "rb") as f:
        hg_rom = f.read()
    with open(ir_path, "rb") as f:
        ir_rom = f.read()

    hg_info = read_nds_info(hg_rom)
    ir_info = read_nds_info(ir_rom)
    hg_fat = parse_fat(hg_rom, hg_info)
    ir_fat = parse_fat(ir_rom, ir_info)
    hg_fnt = parse_fnt(hg_rom, hg_info)
    ir_fnt = parse_fnt(ir_rom, ir_info)
    hg_ovs = parse_overlays(hg_rom, hg_info)
    ir_ovs = parse_overlays(ir_rom, ir_info)

    print(f"HG arm9_size={hg_info['arm9_size']}, overlays={len(hg_ovs)}, files={len(hg_fnt)}")
    print(f"IR arm9_size={ir_info['arm9_size']}, overlays={len(ir_ovs)}, files={len(ir_fnt)}")

    hg_arm9, hg_arm9_ok = decompress_arm9(hg_rom, hg_info)
    ir_arm9, ir_arm9_ok = decompress_arm9(ir_rom, ir_info)
    print(f"arm9 decompressed: HG={hg_arm9_ok} ({len(hg_arm9)}B), IR={ir_arm9_ok} ({len(ir_arm9)}B)")

    for label, buf in [("HG arm9", hg_arm9), ("IR arm9", ir_arm9)]:
        tabs = find_camera_tables(buf, min_run=4)
        print(f"  {label} candidate camera tables: {tabs}")

    # Compare overlays
    changed_ovs = []
    for i in range(min(len(hg_ovs), len(ir_ovs))):
        hg_raw = get_file_bytes(hg_rom, hg_fat, hg_ovs[i]["file_id"])
        ir_raw = get_file_bytes(ir_rom, ir_fat, ir_ovs[i]["file_id"])
        hg_dec, hg_ok = blz_decompress(hg_raw) if hg_ovs[i]["compressed"] else (hg_raw, False)
        ir_dec, ir_ok = blz_decompress(ir_raw) if ir_ovs[i]["compressed"] else (ir_raw, False)
        if hg_dec != ir_dec:
            changed_ovs.append((i, len(hg_dec), len(ir_dec), hg_ok, ir_ok))
        if i == 1 or len(find_camera_tables(hg_dec, min_run=4)) > 0:
            hg_tabs = find_camera_tables(hg_dec, min_run=4)
            ir_tabs = find_camera_tables(ir_dec, min_run=4)
            if hg_tabs or ir_tabs or i == 1:
                print(f"\nOverlay {i:04d} (RAM 0x{hg_ovs[i]['ram_addr']:08x}): HG_len={len(hg_dec)} (blz={hg_ok}), IR_len={len(ir_dec)} (blz={ir_ok})")
                print(f"  HG tables: {hg_tabs}")
                print(f"  IR tables: {ir_tabs}")
                for off, run in hg_tabs:
                    print(f"  --- Table at 0x{off:x} ({run} entries) ---")
                    for idx in range(run):
                        e_hg = unpack_hgss_camera_entry(hg_dec, off + idx * 36)
                        e_ir = unpack_hgss_camera_entry(ir_dec, off + idx * 36) if off + idx * 36 + 36 <= len(ir_dec) else None
                        diff_mark = " <-- CHANGED" if e_ir and e_hg != e_ir else ""
                        print(
                            f"    [{idx:2d}] HG: dist={e_hg['distance']:8.3f} pitch={e_hg['pitch_deg']:7.3f} "
                            f"yaw={e_hg['yaw_deg']:6.2f} fov={e_hg['fov_deg']:6.3f} near={e_hg['near']:6.1f} far={e_hg['far']:6.1f} "
                            f"proj={e_hg['projection']} off=({e_hg['offset_x']:.2f},{e_hg['offset_y']:.2f},{e_hg['offset_z']:.2f}){diff_mark}"
                        )
                        if diff_mark:
                            print(
                                f"         IR: dist={e_ir['distance']:8.3f} pitch={e_ir['pitch_deg']:7.3f} "
                                f"yaw={e_ir['yaw_deg']:6.2f} fov={e_ir['fov_deg']:6.3f} near={e_ir['near']:6.1f} far={e_ir['far']:6.1f} "
                                f"proj={e_ir['projection']} off=({e_ir['offset_x']:.2f},{e_ir['offset_y']:.2f},{e_ir['offset_z']:.2f})"
                            )

    print(f"\nTotal changed overlays ({len(changed_ovs)}): {[x[0] for x in changed_ovs[:30]]}")

    # Check NARCs a/0/6/5, a/0/4/2, a/0/5/5
    for narc_path in ["a/0/6/5", "a/0/4/2", "a/0/5/5"]:
        if narc_path in hg_fnt and narc_path in ir_fnt:
            hg_narc = get_file_bytes(hg_rom, hg_fat, hg_fnt[narc_path])
            ir_narc = get_file_bytes(ir_rom, ir_fat, ir_fnt[narc_path])
            hg_m = parse_narc(hg_narc) or []
            ir_m = parse_narc(ir_narc) or []
            diffs = [idx for idx in range(min(len(hg_m), len(ir_m))) if hg_m[idx] != ir_m[idx]]
            print(f"NARC {narc_path}: HG={len(hg_m)} members, IR={len(ir_m)} members, changed={len(diffs)} {diffs[:15]}")


if __name__ == "__main__":
    main()
