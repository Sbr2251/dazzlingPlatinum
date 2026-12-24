#!/usr/bin/env python3
"""Convert independently built pre-0.1.13 saves with the real game and compare every byte.

    python3 tools/dazzling/test/test_save_upgrade.py --game build_linux_dev/main

No save from that build survives in the tree, so the fixture is assembled here from the old
layout's own arithmetic: unchanged entries carry the fixture save's packed spans (padding and
checksum words included), while SystemData, the daycare, all 540 boxed Pokemon, the 18 box
names, the wallpapers and three recordings hold known values at the old offsets. The expected
image is built separately in Python, so a copy that runs long, an entry read from the wrong
offset or a canary byte touched outside the converted blocks all show up as a byte difference.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "dazzling"))
import run as R  # noqa: E402
import save_tool as S  # noqa: E402
from test_save_layout import sign_block, sign_extra  # noqa: E402

OLD_RAW = [104, 44, 1424, 1908, 940, 280, 160, 804, 488, 2176, 1932, 5120, 2484, 32, 2100, 1120,
           800, 264, 1120, 1568, 444, 368, 1004, 5672, 14, 340, 248, 3016, 3744, 2240, 4088, 4904,
           1672, 40, 8, 64, 8, 74192]
OLD_NORMAL_FOOTER, OLD_NORMAL_SIZE = 0xCF2C, 0xCF40
OLD_BOXES, OLD_BOXES_FOOTER, OLD_BOXES_SIZE = 0xCF40, 0x1F118, 0x121EC
VIDEO_PAGES = (36, 38, 40, 42)


def span(raw):
    return raw + 4 - raw % 4 + 4


def offsets(raws):
    out, at = [], 0
    for i, raw in enumerate(raws):
        out.append(at)
        at += span(raw)
        if i == 36:
            at += S.BLOCK_FOOTER
    return out


OLD_OFF = offsets(OLD_RAW)
SOURCE = S.load(os.path.join(HERE, "fixtures", "fixture_field.sav"))[S.REGION:]  # a half with both blocks


def pattern(seed, n):
    return bytes((seed + i * 7 + i // 251) & 0xFF for i in range(n))


def system_old(seed):
    d = bytearray(104)
    struct.pack_into("<q", d, 0, -1234567 - seed)
    d[8:14] = bytes((seed + i) & 0xFF for i in range(6))
    d[14], d[15] = 7, 19
    struct.pack_into("<i", d, 16, 1)                       # canary
    struct.pack_into("<IIII", d, 20, 2026, 11, 3, 2)       # date
    struct.pack_into("<III", d, 36, 13, 14, 15)            # time
    struct.pack_into("<I", d, 48, 99 + seed)                # day
    struct.pack_into("<qqI", d, 56, 1700000000 + seed, 1700009999, 12)
    d[80] = 1                                               # mystery gift unlocked
    struct.pack_into("<i", d, 84, 424242 + seed)
    return bytes(d)


def system_new(seed):
    old, d = system_old(seed), bytearray(92)
    d[0:16] = old[0:16]
    d[16:52] = old[16:52]                                   # canary, date, time, day
    d[52:72] = old[56:76]                                   # timestamps and penalty, no alignment gap
    d[72] = old[80]
    d[76:80] = old[84:88]
    return bytes(d)


def daycare_old(seed):
    d = bytearray(488)
    for mon in range(2):
        at = mon * 240
        d[at:at + 232] = pattern(seed + mon * 31, 232)
        struct.pack_into("<I", d, at + 232, 5000 + mon)
    struct.pack_into("<IB", d, 480, 0xDEADBEEF, 17)
    return bytes(d)


def daycare_new(seed):
    old, d = daycare_old(seed), bytearray(480)
    for mon in range(2):
        d[mon * 236:mon * 236 + 236] = old[mon * 240:mon * 240 + 236]
    struct.pack_into("<IB", d, 472, 0xDEADBEEF, 17)
    return bytes(d)


def boxes_parts(seed):
    mons = b"".join(pattern(seed + i * 13, 136) for i in range(540))
    names = b"".join(struct.pack("<20H", *[(0x100 + box * 20 + i + seed) & 0xFFFF for i in range(20)])
                     for box in range(18))
    assert len(names) == 720
    return 5 + seed % 3, mons, names, bytes((seed + i) % 24 for i in range(18)), 0xA5


def recording_old(seed, index):
    d = bytearray(pattern(seed + index * 101, 7512))
    struct.pack_into("<I", d, 0, 0x12340000 + index)
    return bytes(d)


def recording_new(seed, index):
    old, d = recording_old(seed, index), bytearray(7504)
    d[0:132] = old[0:132]
    d[132:232] = old[136:236]
    struct.pack_into("<H", d, 132 + 96, S.crc16(d[132:132 + 88]))
    d[232:] = old[240:]
    return bytes(d)


def decorate(half, seed):
    """Pages the conversion has no business touching, plus valid Hall and Route Dex copies."""
    half[32 * S.PAGE:36 * S.PAGE] = pattern(seed + 77, 4 * S.PAGE)
    for i, (_n, page, raw, _p) in enumerate(S.EXTRA_LAYOUT[:2]):
        sign_extra(half, 0, i, page, raw)
    half[OLD_BOXES + OLD_BOXES_SIZE:32 * S.PAGE] = pattern(seed + 78, 32 * S.PAGE - OLD_BOXES - OLD_BOXES_SIZE)
    half[44 * S.PAGE:63 * S.PAGE] = pattern(seed + 79, 19 * S.PAGE)
    start = 63 * S.PAGE
    half[start:start + S.PAGE] = pattern(seed + 80, S.PAGE)
    half[start:start + S.ROUTE_DEX_SIZE] = bytes(S.ROUTE_DEX_SIZE)
    struct.pack_into("<IHHII", half, start, S.ROUTE_DEX_MAGIC, 1, 1008, 42, 9)
    struct.pack_into("<H", half, start + S.ROUTE_DEX_SIZE - 2,
                     S.crc16(half[start:start + S.ROUTE_DEX_SIZE - 2]))


def old_half(seed, counter):
    half = bytearray(pattern(seed + 200, S.REGION))
    for i, (name, _b, new_off, _raw, new_span) in enumerate(S.LAYOUT[:37]):
        if i in (0, 8):
            half[OLD_OFF[i]:OLD_OFF[i] + span(OLD_RAW[i])] = bytes(span(OLD_RAW[i]))
            raw = system_old(seed) if i == 0 else daycare_old(seed)
            half[OLD_OFF[i]:OLD_OFF[i] + len(raw)] = raw
        else:
            half[OLD_OFF[i]:OLD_OFF[i] + new_span] = SOURCE[new_off:new_off + new_span]
    current, mons, names, wallpapers, unlocked = boxes_parts(seed)
    half[OLD_BOXES:OLD_BOXES + span(OLD_RAW[37])] = bytes(span(OLD_RAW[37]))
    struct.pack_into("<I", half, OLD_BOXES, current)
    half[OLD_BOXES + 8:OLD_BOXES + 8 + len(mons)] = mons
    half[OLD_BOXES + 73448:OLD_BOXES + 73448 + 720] = names
    half[OLD_BOXES + 74168:OLD_BOXES + 74186] = wallpapers
    half[OLD_BOXES + 74186] = unlocked
    sign_block(half, 0, 0, OLD_NORMAL_SIZE, 0, counter)
    sign_block(half, 0, OLD_BOXES, OLD_BOXES_SIZE, 1, counter)
    decorate(half, seed)
    for i, page in enumerate(VIDEO_PAGES):
        if i == 2:
            continue  # an unwritten recording keeps its canaries
        start = page * S.PAGE
        half[start:start + 7512] = recording_old(seed, i)
        foot = start + 7512
        struct.pack_into("<IIIH", half, foot, S.SIGNATURE, 11 + i, 7512, 2 + i)
        struct.pack_into("<H", half, foot + 14, S.crc16(half[start:foot + 14]))
    return bytes(half)


def expected_half(seed, counter):
    half = bytearray(old_half(seed, counter))
    half[0:S.BOXES_OFFSET + S.BOXES_SIZE] = bytes(S.BOXES_OFFSET + S.BOXES_SIZE)
    for i, (_n, _b, off, _raw, sp) in enumerate(S.LAYOUT[:37]):
        if i in (0, 8):
            raw = system_new(seed) if i == 0 else daycare_new(seed)
            half[off:off + len(raw)] = raw
        else:
            half[off:off + sp] = SOURCE[off:off + sp]
    current, mons, names, wallpapers, unlocked = boxes_parts(seed)
    struct.pack_into("<I", half, S.BOXES_OFFSET, current)
    half[S.BOXES_OFFSET + 4:S.BOXES_OFFSET + 4 + len(mons)] = mons
    half[S.BOXES_OFFSET + 73444:S.BOXES_OFFSET + 73444 + 720] = names
    half[S.BOXES_OFFSET + 74164:S.BOXES_OFFSET + 74182] = wallpapers
    half[S.BOXES_OFFSET + 74182] = unlocked
    sign_block(half, 0, 0, S.GENERAL_SIZE, 0, counter)
    sign_block(half, 0, S.BOXES_OFFSET, S.BOXES_SIZE, 1, counter)
    for i, page in enumerate(VIDEO_PAGES):
        if i == 2:
            continue
        start = page * S.PAGE
        half[start:start + 7512 + S.CHECK_FOOTER] = bytes(7512 + S.CHECK_FOOTER)
        half[start:start + 7504] = recording_new(seed, i)
        foot = start + 7504
        struct.pack_into("<IIIH", half, foot, S.SIGNATURE, 11 + i, 7504, 2 + i)
        struct.pack_into("<H", half, foot + 14, S.crc16(half[start:foot + 14]))
    return bytes(half)


def boot(game, image, work, name):
    path = os.path.join(work, name + ".bin")
    open(path, "wb").write(image)
    c = R.GameClient(game, work, name, env_extra={"SIM_BOOT_DIRECT_SAVE": "1"},
                     config_extra={"InternalResolutionScale": "1"})
    try:
        try:
            c.cmd({"cmd": "import_save", "path": os.path.abspath(path)})
            c.cmd({"cmd": "step", "frames": 30})
        except R.GameError:
            pass  # the upgrade soft-resets, which ends the process
        return open(c.save_path, "rb").read(), c.save_path
    finally:
        c.close()


def diffs(got, want):
    return [i for i in range(len(want)) if got[i] != want[i]]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", required=True)
    ap.add_argument("--work-root", default=None)
    a = ap.parse_args()
    work = a.work_root or tempfile.mkdtemp(prefix="dz-upgrade-")
    os.makedirs(work, exist_ok=True)
    erased = bytes(b"\xff" * S.REGION)
    cases = {
        "primary": (old_half(3, 7) + erased, expected_half(3, 7) + erased),
        "backup": (erased + old_half(50, 8), erased + expected_half(50, 8)),
        "both": (old_half(3, 7) + old_half(50, 8), expected_half(3, 7) + expected_half(50, 8)),
    }
    for name, (image, want) in cases.items():
        got, _ = boot(a.game, image, work, name)
        bad = diffs(got, want)
        assert not bad, f"{name}: {len(bad)} bytes differ, first at {[hex(i) for i in bad[:12]]}"
        present, problems = S.verify(bytearray(got))
        assert not problems, (name, problems)
        # A second load has nothing left to convert.
        again, _ = boot(a.game, got, work, name + "-again")
        assert again == got, f"{name}: a second load changed {len(diffs(again, got))} bytes"
        print(f"{name}: converted byte for byte, {present} copies verify, second load unchanged")

    # A quick save writes only the normal block, so one boxes copy is the usual shape.
    def only_normal(seed, counter):
        h = bytearray(old_half(seed, counter)); h[OLD_BOXES:OLD_BOXES + OLD_BOXES_SIZE] = b"\xff" * OLD_BOXES_SIZE; return bytes(h)
    def expected_only_normal(seed, counter):
        h = bytearray(only_normal(seed, counter)); h[0:S.GENERAL_SIZE] = expected_half(seed, counter)[0:S.GENERAL_SIZE]
        # recordings in that half still convert
        for i, page in enumerate(VIDEO_PAGES):
            if i != 2: h[page*S.PAGE:(page+2)*S.PAGE] = expected_half(seed, counter)[page*S.PAGE:(page+2)*S.PAGE]
        return bytes(h)
    for name, image, want in (
            ("quick-primary", only_normal(3, 8) + old_half(50, 8), expected_only_normal(3, 8) + expected_half(50, 8)),
            ("quick-backup", old_half(3, 8) + only_normal(50, 8), expected_half(3, 8) + expected_only_normal(50, 8))):
        got, _ = boot(a.game, image, work, name)
        bad = diffs(got, want)
        assert not bad, f"{name}: {len(bad)} bytes differ, first at {[hex(i) for i in bad[:12]]}"
        again, _ = boot(a.game, got, work, name + "-again")
        assert again == got
        print(f"{name}: one boxes copy converted, erased slot kept, reload unchanged")

    # A bad block becomes an erased slot and its good peer still loads, either way round.
    for name, at in (("corrupt-primary", 0x500), ("corrupt-backup", S.REGION + 0x500)):
        broken = bytearray(cases["both"][0]); broken[at] ^= 1
        got, _ = boot(a.game, bytes(broken), work, name)
        base = 0 if at < S.REGION else S.REGION
        assert got[base:base + S.GENERAL_SIZE] == b"\xff" * S.GENERAL_SIZE, name
        assert not S.verify(bytearray(got))[1], (name, S.verify(bytearray(got)))
        print(f"{name}: good peer converted")

    # No loadable pair: the game stops with an error and writes nothing, backup included.
    broken = bytearray(cases["both"][0])
    broken[OLD_BOXES + 9] ^= 1; broken[S.REGION + OLD_BOXES + 9] ^= 1
    path = os.path.join(work, "refused.bin"); open(path, "wb").write(bytes(broken))
    c = R.GameClient(a.game, work, "refused", env_extra={"SIM_BOOT_DIRECT_SAVE": "1"}, config_extra={"InternalResolutionScale": "1"})
    try:
        try:
            c.cmd({"cmd": "import_save", "path": os.path.abspath(path)}); c.cmd({"cmd": "step", "frames": 300})
            raise AssertionError("a refused save reached the game")
        except R.GameError:
            pass
        assert open(c.save_path, "rb").read() == bytes(broken)
        assert not os.path.exists(c.save_path + ".bak")
        assert "stopping without writes" in open(c.stderr_path, errors="ignore").read()
    finally:
        c.close()
    print("refused: error, no writes, no backup")

    blank = bytes(b"\xff" * S.FLASH)
    path = os.path.join(work, "blank.bin"); open(path, "wb").write(blank)
    c = R.GameClient(a.game, work, "blank", env_extra={"SIM_BOOT_DIRECT_SAVE": "1"}, config_extra={"InternalResolutionScale": "1"})
    try:
        c.cmd({"cmd": "import_save", "path": os.path.abspath(path)}); c.cmd({"cmd": "step", "frames": 300})
        assert c.state().get("ok")
    finally:
        c.close()
    print("blank: still a new game")

    current = open(os.path.join(HERE, "fixtures", "fixture_field.sav"), "rb").read()
    got, _ = boot(a.game, current, work, "current")
    assert got == current, "a current save changed on load"
    print("current: unchanged")
    print("test_save_upgrade: ok")


if __name__ == "__main__":
    main()
