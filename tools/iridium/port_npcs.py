#!/usr/bin/env python3
"""Port Gen-5-proportioned human NPC overworld sprites from Pokemon Iridium Demo 0.3
into Dazzling Platinum's res/graphics/field_sprites/npc/ directory.

Reads a/0/8/1 (BTX0 overworld sprites) from the Iridium NDS ROM, decodes each
verified 1:1 NPC sprite's 4bpp textures and 16-color RGB555 palette, maps the
frames into Platinum's exact vertical sprite-sheet order, and writes 4bpp indexed
PNGs (palette index 0 transparent) matching original dimensions.

Usage:
    /home/sreddy9/.venvs/desmume39/bin/python tools/iridium/port_npcs.py
    /home/sreddy9/.venvs/desmume39/bin/python tools/iridium/port_npcs.py --rom /tmp/pokemon_iridium.nds --verify
"""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "follow_mon"))
from build_follow_mon import Narc, NdsRom  # noqa: E402

# Verified 1:1 mapping: Iridium a/0/8/1 index -> Platinum npc/<name>.png
#
# Excluded from a/0/8/1 differing sprites:
# - Player sprites (69..74, 79..82, 87, 89..90, 95..96, 99..100): out of scope
# - HGSS-only / non-Platinum characters (58 gsrivel, 59 daigo, 67 gsboy1, 84 itako_,
#   165 gsleader12, 166 gsleader13, 173..176 rocket/rkanbu, 180 dancer, 244..245 rkanbum2/3)
# - Custom/mismatched replacements in Iridium:
#   66 (HG seven5 -> duplicate Buck, not Mira)
#   103 (HG brains1 -> custom green robot, not Thorton)
#   104 (HG brains2 -> custom purple knight, not Argenta)
#   105 (HG brains3 -> custom orange-hat NPC, not Darach)
#   106 (HG brains4 -> Roxie/custom, not Dahlia)
#   107 (HG princess -> Yellow/straw-hat girl, not Caitlin)
IRIDIUM_NPC_MAP: dict[int, str] = {
    0: "ninja_boy.png",
    1: "twin.png",
    2: "school_kid_m.png",
    3: "youngster.png",
    4: "bug_catcher.png",
    5: "lass.png",
    6: "battle_girl.png",
    7: "school_kid_f.png",
    8: "pokemon_breeder_m.png",
    9: "guitarist.png",
    10: "ace_trainer_m.png",
    11: "ace_trainer_snow_m.png",
    12: "pokemon_breeder_f.png",
    13: "beauty.png",
    14: "ace_trainer_f.png",
    15: "ace_trainer_snow_f.png",
    16: "pokefan_m.png",
    17: "pokefan_f.png",
    18: "expert_m.png",
    19: "expert_f.png",
    20: "cyclist_m.png",
    21: "cyclist_f.png",
    22: "skier_f.png",
    23: "cashier_m.png",
    24: "cashier_f.png",
    25: "scientist_m.png",
    26: "scientist_f.png",
    27: "rich_boy.png",
    28: "lady.png",
    29: "waiter.png",
    30: "waitress.png",
    31: "reporter.png",
    32: "cameraman.png",
    33: "psychic.png",
    34: "collector.png",
    35: "hiker.png",
    36: "roughneck.png",
    37: "policeman.png",
    39: "gentleman.png",
    40: "socialite.png",
    41: "worker.png",
    42: "rancher.png",
    43: "cowgirl.png",
    44: "clown.png",
    45: "artist.png",
    46: "jogger.png",
    47: "ruin_maniac.png",
    48: "black_belt.png",
    49: "camper.png",
    50: "picnicker.png",
    51: "fisherman.png",
    52: "parasol_lady.png",
    53: "sailor.png",
    54: "prof_rowan.png",
    55: "maid.png",
    56: "mystery_gift_deliveryman.png",
    57: "gym_guide.png",
    60: "cynthia.png",
    61: "palmer.png",
    62: "cheryl.png",
    63: "riley.png",
    65: "buck.png",
    133: "pokecenter_nurse.png",
    222: "volkner.png",
}

# For t4x4x12 BTX0s (12 unique frames .0..11), map each of Platinum's 16 slots
# (Up idle/walk1/idle/walk2, Down idle/walk1/idle/walk2, Left ..., Right ...)
# to the 0-based t4x4x12 frame index.
T4X4X12_TO_PLAT16 = [
    0, 7, 0, 8,    # Up:    idle, walk1, idle, walk2
    9, 10, 9, 11,  # Down:  idle, walk1, idle, walk2
    2, 1, 2, 3,    # Left:  idle, walk1, idle, walk2
    4, 5, 4, 6,    # Right: idle, walk1, idle, walk2
]

# Black 2 / Boundless Black 2 a/0/4/8 sequential 12-frame t4x4x12 layout:
# 0..2 = Up (idle, walk1, walk2), 3..5 = Down, 6..8 = Left, 9..11 = Right.
BW2_T4X4X12_TO_PLAT16 = [
    0, 1, 0, 2,    # Up:    idle, walk1, idle, walk2
    3, 4, 3, 5,    # Down:  idle, walk1, idle, walk2
    6, 7, 6, 8,    # Left:  idle, walk1, idle, walk2
    9, 10, 9, 11,  # Right: idle, walk1, idle, walk2
]

# Complete, visually verified Gen 5 Sinnoh NPCs from Black 2 / Boundless Black 2 (a/0/4/8).
# Note: Barry (3489) has blank Up frames (0..2) in Boundless Black 2 and is excluded;
# Roark/Gardenia/Maylene/Crasher Wake/Fantina/Byron/Candice have no overworld BTX0 in BW2 PWT.
BW2_NPC_MAP: dict[int, str] = {
    112: "looker.png",   # Official Black 2 Looker
    3503: "cyrus.png",   # Boundless Black 2 Cyrus
}


def parse_nns_dict(data: bytes, dict_ofs: int) -> list[tuple[str, bytes]]:
    _, count, _, _, ofs_entry = struct.unpack_from("<BBHHH", data, dict_ofs)
    pos = dict_ofs + ofs_entry
    unit_size, _ = struct.unpack_from("<HH", data, pos)
    entries_pos = pos + 4
    names_pos = entries_pos + count * unit_size
    out: list[tuple[str, bytes]] = []
    for i in range(count):
        payload = data[entries_pos + i * unit_size : entries_pos + (i + 1) * unit_size]
        name = (
            data[names_pos + i * 16 : names_pos + (i + 1) * 16]
            .rstrip(b"\x00")
            .decode("ascii", "replace")
        )
        out.append((name, payload))
    return out


def decode_btx0_to_platinum_sheet(
    btx_data: bytes,
    expected_frames: int,
    t4x4x12_remap: list[int] | None = None,
) -> tuple[list[int], list[int]]:
    """Decode a 32x32 4bpp BTX0 into (flat_palette_48, flat_pixel_indices)."""
    if btx_data[:4] != b"BTX0":
        raise ValueError(f"Expected BTX0 magic, got {btx_data[:4]!r}")
    blk_ofs = struct.unpack_from("<I", btx_data, 0x10)[0]
    if btx_data[blk_ofs : blk_ofs + 4] != b"TEX0":
        raise ValueError("Missing TEX0 block")

    _, _, t_dict, _, _, t_ofs = struct.unpack_from("<IHHHHI", btx_data, blk_ofs + 8)
    _, _, _, p_dict, _, p_ofs = struct.unpack_from("<IHHHHI", btx_data, blk_ofs + 0x2C)

    tex_entries = parse_nns_dict(btx_data, blk_ofs + t_dict)
    pal_base = blk_ofs + p_ofs

    flat_pal: list[int] = []
    for c in range(16):
        rgb555 = struct.unpack_from("<H", btx_data, pal_base + c * 2)[0]
        r = ((rgb555 >> 0) & 31) * 255 // 31
        g = ((rgb555 >> 5) & 31) * 255 // 31
        b = ((rgb555 >> 10) & 31) * 255 // 31
        flat_pal.extend((r, g, b))

    # Decode each texture entry keyed by numeric suffix
    by_suffix: dict[int, list[int]] = {}
    is_t4x4x12 = False
    for name, payload in tex_entries:
        if name.startswith("t4x4x12."):
            is_t4x4x12 = True
        suffix = int(name.rsplit(".", 1)[-1])
        param, _ = struct.unpack("<II", payload)
        vram_off = (param & 0xFFFF) << 3
        w = 8 << ((param >> 20) & 7)
        h = 8 << ((param >> 23) & 7)
        fmt = (param >> 26) & 7
        if (w, h) != (32, 32) or fmt != 3:
            raise ValueError(f"Unexpected texture {name}: {w}x{h} fmt={fmt}")
        raw = btx_data[blk_ofs + t_ofs + vram_off : blk_ofs + t_ofs + vram_off + 512]
        px: list[int] = []
        for byte in raw:
            px.append(byte & 0xF)
            px.append((byte >> 4) & 0xF)
        by_suffix[suffix] = px

    pixels: list[int] = []
    if is_t4x4x12:
        if expected_frames != 16:
            raise ValueError(f"t4x4x12 cannot fill {expected_frames} frames")
        remap = t4x4x12_remap if t4x4x12_remap is not None else T4X4X12_TO_PLAT16
        for src_idx in remap:
            pixels.extend(by_suffix[src_idx])
    else:
        if len(by_suffix) != expected_frames:
            raise ValueError(
                f"Frame count mismatch: BTX0 has {len(by_suffix)}, expected {expected_frames}"
            )
        for frame_idx in range(1, expected_frames + 1):
            pixels.extend(by_suffix[frame_idx])

    return flat_pal, pixels


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rom",
        type=Path,
        default=Path("/tmp/pokemon_iridium.nds"),
        help="Path to Pokemon Iridium Demo 0.3 NDS ROM",
    )
    parser.add_argument(
        "--bw2-rom",
        type=Path,
        default=Path("/tmp/boundless_black2.nds"),
        help="Optional path to Boundless Black 2 NDS ROM for Looker & Cyrus (a/0/4/8)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Decode and validate without writing files",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify all target PNGs after writing",
    )
    args = parser.parse_args()

    npc_dir = REPO_ROOT / "res" / "graphics" / "field_sprites" / "npc"
    with args.rom.open("rb") as f:
        rom = NdsRom(f)
        narc = Narc(rom.file_by_path("a/0/8/1"))

    converted = 0
    all_targets: list[str] = []
    for ir_idx, filename in sorted(IRIDIUM_NPC_MAP.items()):
        target_path = npc_dir / filename
        if not target_path.exists():
            raise FileNotFoundError(f"Missing target Platinum NPC sprite: {target_path}")

        with Image.open(target_path) as orig:
            orig_size = orig.size
            if orig.mode != "P" or orig_size[0] != 32 or orig_size[1] % 32 != 0:
                raise ValueError(f"Unexpected target format for {target_path}: {orig.size} {orig.mode}")
            expected_frames = orig_size[1] // 32

        flat_pal, pixels = decode_btx0_to_platinum_sheet(narc.files[ir_idx], expected_frames)
        if not args.dry_run:
            out_im = Image.new("P", orig_size)
            out_im.putpalette(flat_pal)
            out_im.putdata(pixels)
            out_im.save(target_path, bits=4, transparency=0)
        converted += 1
        all_targets.append(filename)

    print(f"{'Validated' if args.dry_run else 'Converted'} {converted} NPC sprites from {args.rom}")

    if args.bw2_rom.exists():
        with args.bw2_rom.open("rb") as f:
            bw2_narc = Narc(NdsRom(f).file_by_path("a/0/4/8"))
        bw2_converted = 0
        for b2_idx, filename in sorted(BW2_NPC_MAP.items()):
            target_path = npc_dir / filename
            with Image.open(target_path) as orig:
                orig_size = orig.size
                expected_frames = orig_size[1] // 32
            flat_pal, pixels = decode_btx0_to_platinum_sheet(
                bw2_narc.files[b2_idx], expected_frames, t4x4x12_remap=BW2_T4X4X12_TO_PLAT16
            )
            if not args.dry_run:
                out_im = Image.new("P", orig_size)
                out_im.putpalette(flat_pal)
                out_im.putdata(pixels)
                out_im.save(target_path, bits=4, transparency=0)
            bw2_converted += 1
            all_targets.append(filename)
        print(f"{'Validated' if args.dry_run else 'Converted'} {bw2_converted} NPC sprites from {args.bw2_rom}")

    if args.verify and not args.dry_run:
        for filename in all_targets:
            target_path = npc_dir / filename
            with Image.open(target_path) as im:
                assert im.mode == "P", f"{filename}: mode {im.mode} != P"
                assert im.size[0] == 32 and im.size[1] in (512, 544), f"{filename}: bad size {im.size}"
                assert im.info.get("transparency") == 0, f"{filename}: transparency != 0"
                pal = im.getpalette()
                assert pal is not None and len(pal) // 3 <= 16, f"{filename}: >16 colors"
                px_all = list(im.getdata())
                assert any(px != 0 for px in px_all), f"{filename}: empty image"
                # Verify every 32x32 frame has visible pixels (catches blank directions like Barry's Up!)
                for fi in range(im.size[1] // 32):
                    fr = px_all[fi * 1024 : (fi + 1) * 1024]
                    assert any(px != 0 for px in fr), f"{filename}: frame {fi} is blank!"
            with target_path.open("rb") as f:
                sig = f.read(8)
                length, ctype = struct.unpack(">I4s", f.read(8))
                _, _, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", f.read(length))
                assert bit_depth == 4 and color_type == 3, (
                    f"{filename}: bit_depth={bit_depth} color_type={color_type}"
                )
        print(f"Verified all {len(all_targets)} converted NPC PNGs (4bpp indexed, <=16 colors, transparency=0, all frames non-blank)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
