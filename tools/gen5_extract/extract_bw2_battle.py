#!/usr/bin/env python3
"""Extract compact Gen 5 (BW2 / Platinum Reforged) battle assets from user's black2.nds
and repo trainer sheets into an untracked output directory (~4-8 MB total).

Usage (full, with the Black 2 ROM for the 3D stages):
  python3 tools/gen5_extract/extract_bw2_battle.py \
      --bw2-rom ~/Documents/dazzlingPlatinum/ignoreRoms/black2.nds \
      --out ~/dz-team/gen5-assets

Usage (no ROM: keep the stages of an existing set, regenerate trainers/balls/UI into a new directory):
  python3 tools/gen5_extract/extract_bw2_battle.py \
      --base ~/dz-team/gen5-assets --out ~/dz-team.noindex/gen5-assets-parity

See README.md for the throw-asset loader contract.
"""
import argparse
import json
import math
import os
import re
import shutil
import struct
import sys
import zlib

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", ".."))
sys.path.insert(0, SCRIPT_DIR)

import nsbmd_to_glb as conv
import ball_sprites
import trainer_sprites


# ---- Minimal stdlib NDS ROM + NARC reader (zero external dependencies!) ----

class NdsRom:
    def __init__(self, path: str):
        with open(path, "rb") as _rf:
            self.data = _rf.read()
        if len(self.data) < 0x200:
            raise ValueError("NDS ROM too small")
        code = self.data[0x0C:0x10].decode("ascii", errors="replace")
        if code not in ("IREO", "IRDO", "IREJ", "IRDJ", "IRAO", "IRBO"):
            print(f"WARNING: unexpected NDS game code {code!r} (expected BW2 IREO/IRDO)")
        self.code = self.data[0x0C:0x10].decode("ascii", "replace")
        fnt_off, fnt_sz, fat_off, fat_sz = struct.unpack_from("<4I", self.data, 0x40)
        self.fat = []
        for i in range(fat_sz // 8):
            s, e = struct.unpack_from("<2I", self.data, fat_off + i * 8)
            self.fat.append((s, e))
        self.paths = {}
        self._walk_fnt(fnt_off, 0xF000, "")

    def _walk_fnt(self, fnt_off: int, dir_id: int, prefix: str):
        idx = dir_id & 0x0FFF
        sub_off, first_file, _parent = struct.unpack_from("<IHH", self.data, fnt_off + idx * 8)
        p = fnt_off + sub_off
        fid = first_file
        while True:
            b = self.data[p]
            p += 1
            if b == 0:
                break
            is_dir = (b & 0x80) != 0
            nlen = b & 0x7F
            name = self.data[p : p + nlen].decode("ascii", "replace")
            p += nlen
            full = f"{prefix}/{name}" if prefix else name
            if is_dir:
                child_id = struct.unpack_from("<H", self.data, p)[0]
                p += 2
                self._walk_fnt(fnt_off, child_id, full)
            else:
                self.paths[full] = fid
                fid += 1

    def file_by_path(self, rel_path: str) -> bytes:
        fid = self.paths[rel_path]
        s, e = self.fat[fid]
        return self.data[s:e]


def read_narc(buf: bytes):
    assert buf[:4] == b"NARC", f"Expected NARC, got {buf[:4]!r}"
    btaf_off = 16
    assert buf[btaf_off : btaf_off + 4] == b"BTAF"
    btaf_sz, count = struct.unpack_from("<II", buf, btaf_off + 4)
    entries = [struct.unpack_from("<II", buf, btaf_off + 12 + i * 8) for i in range(count)]
    btnf_off = btaf_off + btaf_sz
    btnf_sz = struct.unpack_from("<I", buf, btnf_off + 4)[0]
    gmif_off = btnf_off + btnf_sz
    assert buf[gmif_off : gmif_off + 4] == b"GMIF"
    data_base = gmif_off + 8
    return [buf[data_base + s : data_base + e] for s, e in entries]


# ---- Minimal stdlib PNG decoder (for indexed 8-bit / 4-bit Platinum trainer PNGs) ----

def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def decode_indexed_png_to_rgba(path: str):
    """Decode an 8-bit/4-bit indexed PNG (color index 0 = transparent) -> (w, h, rgba_bytes)."""
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    w = h = bd = ct = 0
    plte = []
    idat = bytearray()
    while pos < len(data):
        ln = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + ln]
        pos += 12 + ln
        if tag == b"IHDR":
            w, h, bd, ct = struct.unpack_from(">IIBB", body, 0)
        elif tag == b"PLTE":
            plte = [tuple(body[i : i + 3]) for i in range(0, len(body), 3)]
        elif tag == b"IDAT":
            idat.extend(body)
    raw = zlib.decompress(bytes(idat))
    if ct == 3 and bd == 8:
        bpp = 1
        stride = w
    elif ct == 3 and bd == 4:
        bpp = 1
        stride = (w + 1) // 2
    elif ct == 6 and bd == 8:
        bpp = 4
        stride = w * 4
    elif ct == 2 and bd == 8:
        bpp = 3
        stride = w * 3
    else:
        raise ValueError(f"Unsupported PNG format ct={ct} bd={bd} in {path}")

    recon = bytearray(h * stride)
    for y in range(h):
        ftype = raw[y * (stride + 1)]
        row_in = raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)]
        row_out = y * stride
        prev_out = (y - 1) * stride
        for x in range(stride):
            v = row_in[x]
            a = recon[row_out + x - bpp] if x >= bpp else 0
            b = recon[prev_out + x] if y > 0 else 0
            c = recon[prev_out + x - bpp] if (y > 0 and x >= bpp) else 0
            if ftype == 0:
                recon[row_out + x] = v
            elif ftype == 1:
                recon[row_out + x] = (v + a) & 0xFF
            elif ftype == 2:
                recon[row_out + x] = (v + b) & 0xFF
            elif ftype == 3:
                recon[row_out + x] = (v + ((a + b) >> 1)) & 0xFF
            elif ftype == 4:
                recon[row_out + x] = (v + _paeth(a, b, c)) & 0xFF

    out = bytearray(w * h * 4)
    if ct == 3 and bd == 8:
        for i in range(w * h):
            idx = recon[i]
            if idx == 0:
                out[i * 4 : i * 4 + 4] = b"\x00\x00\x00\x00"
            else:
                r, g, b = plte[idx] if idx < len(plte) else (255, 0, 255)
                out[i * 4 : i * 4 + 4] = bytes((r, g, b, 255))
    elif ct == 3 and bd == 4:
        for y in range(h):
            for x in range(w):
                byte = recon[y * stride + (x >> 1)]
                idx = (byte >> 4) if (x & 1) == 0 else (byte & 0xF)
                oi = (y * w + x) * 4
                if idx == 0:
                    out[oi : oi + 4] = b"\x00\x00\x00\x00"
                else:
                    r, g, b = plte[idx] if idx < len(plte) else (255, 0, 255)
                    out[oi : oi + 4] = bytes((r, g, b, 255))
    elif ct == 6:
        out[:] = recon
    elif ct == 2:
        for i in range(w * h):
            out[i * 4 : i * 4 + 3] = recon[i * 3 : i * 3 + 3]
            out[i * 4 + 3] = 255
    return w, h, bytes(out)


def pack_vertical_platinum_strip_to_horizontal(path: str, out_png: str, max_frames: int = 8):
    """Slice Platinum's 80x(80*N + N-1) vertical sheet into clean horizontal (N*80)x80 RGBA PNG."""
    w, h, rgba = decode_indexed_png_to_rgba(path)
    if w == 80 and h >= 80:
        # Frames are 80x80 with 1px horizontal divider between frames (80, 161, 242, ..., 647)
        frames = []
        y = 0
        while y + 80 <= h and len(frames) < max_frames:
            frame = bytearray(80 * 80 * 4)
            non_empty = False
            for row in range(80):
                src_off = ((y + row) * w) * 4
                dst_off = (row * 80) * 4
                chunk = rgba[src_off : src_off + 80 * 4]
                if not non_empty and any(chunk[3::4]):
                    non_empty = True
                frame[dst_off : dst_off + 80 * 4] = chunk
            if non_empty or len(frames) == 0:
                frames.append(bytes(frame))
            y += 81
        n = len(frames)
        out_w = 80 * n
        out_h = 80
        horiz = bytearray(out_w * out_h * 4)
        for fi, fr in enumerate(frames):
            for row in range(80):
                src = row * 80 * 4
                dst = (row * out_w + fi * 80) * 4
                horiz[dst : dst + 80 * 4] = fr[src : src + 80 * 4]
        os.makedirs(os.path.dirname(out_png), exist_ok=True)
        open(out_png, "wb").write(conv._png_encode_rgba(out_w, out_h, bytes(horiz)))
        return n, 80, 80
    # Fallback: single frame as-is
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    open(out_png, "wb").write(conv._png_encode_rgba(w, h, rgba))
    return 1, w, h


def generate_ui_vfx_sprites(ui_dir: str):
    """Generate the golden-white radial starburst and the party ball icons."""
    os.makedirs(ui_dir, exist_ok=True)

    # pokeball_spin.png comes from the authentic Platinum Poke Ball art now (ball_sprites.build_balls)

    # 2. starburst.png: 128x128 BW2 golden-white radial starburst with 8 sharp light rays & warm glowing center (matches battle.gif!)
    sw, sh = 128, 128
    sb = bytearray(sw * sh * 4)
    for y in range(sh):
        for x in range(sw):
            dx = (x - 63.5) / 63.5
            dy = (y - 63.5) / 63.5
            r = math.sqrt(dx * dx + dy * dy)
            if r >= 1.0:
                continue
            ang = math.atan2(dy, dx)
            # 8 sharp primary rays + 8 subtle secondary rays
            rays = pow(max(0.0, math.cos(ang * 8.0)), 6.0) * max(0.0, 1.0 - r * 0.92)
            rays2 = pow(max(0.0, math.cos(ang * 8.0 + math.pi / 8.0)), 10.0) * max(0.0, 1.0 - r * 1.15) * 0.55
            core = math.exp(-r * r * 10.5)
            halo = math.exp(-r * r * 3.8) * 0.65
            v = min(1.0, core * 1.35 + halo + rays * 0.95 + rays2)
            if v < 0.02:
                continue
            # White core -> warm golden-yellow mid -> soft golden rays
            red = int(min(255, 255 * min(1.0, v * 1.35)))
            grn = int(min(255, 255 * min(1.0, v * 1.12 + core * 0.35)))
            blu = int(min(255, 255 * min(1.0, core * 1.15 + rays * 0.45 + v * 0.35)))
            alp = int(min(255, 255 * min(1.0, v * 1.2)))
            oi = (y * sw + x) * 4
            sb[oi : oi + 4] = bytes((red, grn, blu, alp))
    open(os.path.join(ui_dir, "starburst.png"), "wb").write(conv._png_encode_rgba(sw, sh, bytes(sb)))

    # 3. party_balls.png: 4 icons x 16x16 (0=healthy, 1=status, 2=fainted, 3=empty) matching BW2 ball gauge!
    bw, bh, bn = 16, 16, 4
    pbi = bytearray(bw * bn * bh * 4)
    for k in range(bn):
        for y in range(bh):
            for x in range(bw):
                dx = (x - 7.5) / 6.2
                dy = (y - 7.5) / 6.2
                r2 = dx * dx + dy * dy
                if r2 > 1.0:
                    continue
                r = math.sqrt(r2)
                if k == 3:  # empty slot: dark translucent ring
                    col = (24, 24, 28, 220) if r > 0.72 else ((86, 92, 102, 160) if abs(dy) > 0.16 else (28, 28, 34, 200))
                else:
                    if r > 0.78:
                        col = (18, 18, 22, 255)
                    elif abs(dy) < 0.17:
                        col = (22, 22, 26, 255)
                    elif r < 0.30:
                        col = (255, 255, 255, 255)
                    elif dy < 0.0:
                        if k == 0:
                            col = (232, 68, 56, 255)   # healthy red
                        elif k == 1:
                            col = (232, 168, 44, 255)  # status amber
                        else:
                            col = (96, 102, 114, 255)  # fainted slate
                    else:
                        col = (242, 244, 248, 255) if k != 2 else (130, 134, 144, 255)
                oi = (y * (bw * bn) + k * bw + x) * 4
                pbi[oi : oi + 4] = bytes(col)
    open(os.path.join(ui_dir, "party_balls.png"), "wb").write(conv._png_encode_rgba(bw * bn, bh, bytes(pbi)))


def extract_stages(rom_path: str, stages_dir: str):
    """BW2 3D battle stages (needs the Black 2 ROM)."""
    rom = NdsRom(os.path.expanduser(rom_path))
    print(f"Opened BW2 ROM: code={rom.code}, {len(rom.paths)} files")
    btlv = read_narc(rom.file_by_path("a/0/1/1"))
    bgdata = read_narc(rom.file_by_path("a/1/5/1"))
    f1 = bgdata[1]  # 47 fields (64 B each: 8 variant model IDs)
    f2 = bgdata[2]  # 35 stages (66 B each: edge(2) + 8 model IDs [4 variants x 2 sides])

    def get_field_bmd(field_idx: int, variant: int = 0):
        ids = struct.unpack_from("<8H", f1, field_idx * 64)
        fid = ids[variant] if ids[variant] != 0xFFFF else ids[0]
        return btlv[fid] if fid < len(btlv) else b""

    def get_stage_bmds(stage_idx: int, variant: int = 0):
        ids = struct.unpack_from("<8H", f2, stage_idx * 66 + 2)
        s0 = ids[variant * 2] if ids[variant * 2] != 0xFFFF else ids[0]
        s1 = ids[variant * 2 + 1] if ids[variant * 2 + 1] != 0xFFFF else ids[1]
        return (btlv[s0] if s0 < len(btlv) else b""), (btlv[s1] if s1 < len(btlv) else b"")

    # 1. Extract BW2 3D Battle Stages mapped to Sinnoh biomes & arenas!
    # field[1]=batt_bg02a (vibrant open grass/route sunset!), stage[1]=batt_stage02a (circular grassy pad!)
    ARENA_MAP = {
        "plain_route":      (1, 1, 0),   # Exact battle.gif Route 202 open grass + grassy circular pads!
        "tall_grass":       (1, 1, 0),
        "forest":           (3, 1, 0),   # batt_bg04a wooded field + grassy circular pads
        "city":             (0, 0, 0),   # batt_bg01 urban/city + paved circular pads
        "water_lake":       (2, 8, 0),   # batt_bg03 water + water pads
        "beach_sand":       (6, 9, 0),   # batt_bg07 beach/sand + sand pads
        "cave":             (4, 4, 0),   # batt_bg05 cavern + rocky cave pads
        "mountain":         (7, 7, 0),   # batt_bg08 mountain + rocky pads
        "snow":             (8, 10, 0),  # batt_bg09 snowfield + snow pads
        "indoors_gym":      (5, 5, 0),   # batt_bg06 indoor gym + indoor pads
        "league":           (11, 13, 0), # batt_bg14 League/Champion + ornate pads
        "distortion_world": (15, 17, 0), # batt_bg18 cosmic/distortion + dark pads
        "spear_pillar":     (13, 15, 0), # batt_bg16 ruins/pillar
        "bridge":           (9, 3, 0),   # batt_bg10 bridge/metal
        "indoors_dark":     (10, 11, 0), # batt_bg11 dark interior (Old Chateau / Galactic)
        "gym_oreburgh":     (4, 4, 0),
        "gym_eterna":       (3, 1, 0),
        "gym_veilstone":    (5, 5, 0),
        "gym_pastoria":     (2, 8, 0),
        "gym_hearthome":    (10, 11, 0),
        "gym_canalave":     (9, 3, 0),
        "gym_snowpoint":    (8, 10, 0),
        "gym_sunyshore":    (12, 14, 0),
        "elite_cynthia":    (14, 16, 0),
    }

    stage_meta = {}
    total_stage_bytes = 0
    for name, (fi, si, var) in ARENA_MAP.items():
        fb = get_field_bmd(fi, var)
        s0, s1 = get_stage_bmds(si, var)
        out_glb = os.path.join(stages_dir, f"{name}.glb")
        nprims, nbytes = conv.combine_bw2_arena(fb, s0, s1, out_glb, emerald_pads=(name in ("plain_route", "tall_grass", "forest")))
        stage_meta[name] = {"field": fi, "stage": si, "prims": nprims, "bytes": nbytes}
        total_stage_bytes += nbytes
    print(f"Extracted {len(stage_meta)} BW2 3D arenas -> {total_stage_bytes/1024:.1f} KB total")
    return rom.code, stage_meta


def resolve_trainer_class_dirs(repo_root: str):
    """{TRAINER_CLASS_* enum position: (enum name, res/trainers/classes/<dir>)} for every class with a front.png."""
    classes_root = os.path.join(repo_root, "res", "trainers", "classes")
    tr_classes = [l.strip() for l in open(os.path.join(repo_root, "generated", "trainer_classes.txt")) if l.strip()]
    class_dirs = set(os.listdir(classes_root))
    out = {}
    for cid, cname in enumerate(tr_classes):
        slug = cname.replace("TRAINER_CLASS_", "").lower()
        # Try direct match and common Platinum naming aliases
        candidates = [
            slug,
            slug.replace("gym_leader_", "leader_"),
            slug.replace("galactic_", "team_galactic_"),
            slug.replace("champion", "champion_cynthia"),
            slug.replace("pokemon_trainer_", "trainer_"),
            slug.replace("pkmn_trainer_", "trainer_"),
        ]
        chosen = None
        for cand in candidates:
            if cand in class_dirs and os.path.exists(os.path.join(classes_root, cand, "front.png")):
                chosen = cand
                break
        if chosen is None:
            # Fuzzy fallback: suffix match (os.listdir order, as before)
            for d in class_dirs:
                if d.endswith(slug) and os.path.exists(os.path.join(classes_root, d, "front.png")):
                    chosen = d
                    break
        if chosen is not None:
            out[cid] = (cname, chosen)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bw2-rom", help="Clean Pokemon Black 2 / White 2 .nds ROM: (re)extracts the 3D stages. "
                    "Without it the stages (and their manifest entries) are kept from --base / --out")
    ap.add_argument("--out", required=True,
                    help="Output directory (untracked, e.g. ~/dz-team.noindex/gen5-assets-parity)")
    ap.add_argument("--base", help="Existing asset directory copied into --out first (e.g. ~/dz-team/gen5-assets); "
                    "never modified")
    ap.add_argument("--bw2-decomp", default=os.path.expanduser("~/dz-team.noindex/gen5-ref/pokebw2"),
                    help="pokebw2 decomp checkout with extracted res/trainers/sprites (Black 2 MCSS trainer sprites)")
    ap.add_argument("--reforged", default=os.path.expanduser("~/dz-team.noindex/gen5-ref/platinum-reforged-anvil"),
                    help="Platinum Reforged (anvil) checkout: its tools/port retexture settings recolour Black 2 "
                    "trainers to Platinum's look, as in battle.gif")
    ap.add_argument("--header", default=os.path.join(REPO_ROOT, "include", "battle", "battle_gen5_throw_data.h"),
                    help="Where to write the generated C timing header ('' to skip)")
    ap.add_argument("--no-bw2-trainers", action="store_true",
                    help="Platinum art only: no Black 2 throw animations (still frames and Platinum intros)")
    args = ap.parse_args()

    out_dir = os.path.expanduser(args.out)
    if args.base:
        base = os.path.abspath(os.path.expanduser(args.base))
        if os.path.abspath(out_dir) == base:
            sys.exit("--base and --out must differ (the base directory is never modified)")
        shutil.copytree(base, out_dir, dirs_exist_ok=True)
        print(f"Copied {base} -> {out_dir}")
    stages_dir = os.path.join(out_dir, "stages")
    trainers_dir = os.path.join(out_dir, "trainers")
    ui_dir = os.path.join(out_dir, "ui")
    os.makedirs(stages_dir, exist_ok=True)
    os.makedirs(trainers_dir, exist_ok=True)
    os.makedirs(ui_dir, exist_ok=True)

    old_manifest = {}
    if os.path.exists(os.path.join(out_dir, "manifest.json")):
        old_manifest = json.load(open(os.path.join(out_dir, "manifest.json")))
    if args.bw2_rom:
        rom_code, stage_meta = extract_stages(args.bw2_rom, stages_dir)
    else:
        rom_code, stage_meta = old_manifest.get("source_rom_code"), old_manifest.get("stages", {})
        print(f"No --bw2-rom: keeping {len(stage_meta)} existing stages")

    # 2. Extract ALL Platinum Trainer Fronts + Dawn/Lucas/Partner Animated Back-Throw strips!
    classes_root = os.path.join(REPO_ROOT, "res", "trainers", "classes")
    tr_classes = [l.strip() for l in open(os.path.join(REPO_ROOT, "generated", "trainer_classes.txt")) if l.strip()]
    tr_meta = {"fronts": {}, "backs": {}}

    # Back-throw animated strips (Dawn, Lucas, Rival, Partners)
    BACK_MAP = {
        "player_male": "back_player_m.png",
        "player_female": "back_player_f.png",
        "rival": "back_rival.png",
        "trainer_cheryl": "back_cheryl.png",
        "trainer_riley": "back_riley.png",
        "trainer_marley": "back_marley.png",
        "trainer_buck": "back_buck.png",
        "trainer_mira": "back_mira.png",
    }
    for dname, fname in BACK_MAP.items():
        src = os.path.join(classes_root, dname, "back.png")
        if os.path.exists(src):
            nf, fw, fh = pack_vertical_platinum_strip_to_horizontal(src, os.path.join(trainers_dir, fname), max_frames=5)
            tr_meta["backs"][dname] = {"file": fname, "frames": nf, "w": fw, "h": fh}

    # Front sprites for every TRAINER_CLASS_* enum ID!
    class_dirs_by_id = resolve_trainer_class_dirs(REPO_ROOT)
    front_count = 0
    for cid, (cname, chosen) in sorted(class_dirs_by_id.items()):
        src = os.path.join(classes_root, chosen, "front.png")
        fname = f"front_{cid:03d}.png"
        nf, fw, fh = pack_vertical_platinum_strip_to_horizontal(src, os.path.join(trainers_dir, fname), max_frames=8)
        tr_meta["fronts"][str(cid)] = {"class": cname, "dir": chosen, "file": fname, "frames": nf, "w": fw, "h": fh}
        front_count += 1
    print(f"Extracted {front_count}/{len(tr_classes)} trainer fronts + {len(tr_meta['backs'])} animated back-throw strips")

    # 3. Gen 5 throw choreography data: trainer throw/intro/back strips + schedule, per-ball spin strips
    bw2_sprites = None
    if not args.no_bw2_trainers:
        cand = os.path.join(os.path.expanduser(args.bw2_decomp), "res", "trainers", "sprites")
        if os.path.isdir(os.path.join(cand, "front")):
            bw2_sprites = cand
        else:
            print(f"WARNING: no Black 2 trainer sprites at {cand}: Platinum still frames only")
    reforged_port = os.path.join(os.path.expanduser(args.reforged), "tools", "port")
    schedule = trainer_sprites.build_trainers(REPO_ROOT, trainers_dir, class_dirs_by_id, bw2_sprites,
                                              reforged_port if os.path.isdir(reforged_port) else None)
    for key, entry in schedule.items():
        if key.isdigit() and entry.get("source", "").startswith("bw2"):
            tr_meta["fronts"][str(int(key))].update({"frames": 1, "source": entry["source"]})
    tr_meta["throw_schedule"] = "throw_schedule.json"

    # 4. UI & VFX sprites: generated starburst / party balls, authentic per-ball spin strips (and the
    #    pokeball_spin.png fallback, regenerated from the authentic Poke Ball)
    generate_ui_vfx_sprites(ui_dir)
    ball_index = ball_sprites.build_balls(REPO_ROOT, ui_dir)
    print("UI & VFX sprites: starburst.png, party_balls.png (generated), balls/*.png + pokeball_spin.png (Platinum art)")

    if args.header:
        trainer_sprites.write_header(schedule, ball_index, args.header)
        print(f"Wrote {args.header}")

    # 5. Write manifest.json
    manifest = {
        "version": 2,
        "source_rom_code": rom_code,
        "stages": stage_meta,
        "trainers": tr_meta,
        "balls": {"index": "ui/balls/index.json", "count": len(ball_index["balls"])},
    }
    open(os.path.join(out_dir, "manifest.json"), "w").write(json.dumps(manifest, indent=2))
    total_sz = sum(
        os.path.getsize(os.path.join(dp, fn))
        for dp, _, fns in os.walk(out_dir)
        for fn in fns
    )
    print(f"DONE: {out_dir} total size = {total_sz / 1048576:.2f} MB")


if __name__ == "__main__":
    main()
