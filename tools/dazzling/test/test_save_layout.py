#!/usr/bin/env python3
"""The game and save_tool.py have to describe the same bytes.

The manifest is written down twice on purpose, once in C and once in Python, so this test is
what stops the two copies drifting. It also builds a save with every extra page and both Route
Dex copies present, since no save in the tree has them, and checks that verify() catches a
moved footer, a wrong size and a flipped byte.
"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "dazzling"))
import save_tool as S  # noqa: E402


def c_layout():
    text = open(os.path.join(ROOT, "src", "savedata", "save_table.c")).read()
    body = text.split("const SaveLayoutEntry gSaveLayout[] = {")[1].split("};")[0]
    rows = []
    for name, block, off, raw, span in re.findall(
            r"SAVE_TABLE_ENTRY_(\w+), SAVE_BLOCK_ID_(\w+), (0x[0-9A-F]+), (\d+), (\d+)", body):
        rows.append((name, 1 if block == "BOXES" else 0, int(off, 16), int(raw), int(span)))
    body = text.split("const SaveLayoutExtra gExtraSaveLayout[] = {")[1].split("};")[0]
    extras = [(n, int(p), int(r), int(c)) for n, p, r, c in re.findall(
            r"EXTRA_SAVE_TABLE_ENTRY_(\w+), (\d+), (\d+), (\d+)", body)]
    header = open(os.path.join(ROOT, "include", "savedata", "save_table.h")).read()
    consts = {n: int(v, 0) for n, v in re.findall(r"#define (SAVE_LAYOUT_\w+)\s+(0x[0-9A-F]+|\d+)", header)}
    return rows, extras, consts, text


def sign_block(data, base, off, size, block, counter=7):
    foot = base + off + size - S.BLOCK_FOOTER
    struct.pack_into("<IIII", data, foot, counter, counter + 1, size, S.SIGNATURE)
    data[foot + 16] = block
    data[foot + 17] = 0
    struct.pack_into("<H", data, foot + 18, S.crc16(data[base + off:foot]))


def sign_extra(data, base, index, page, raw):
    start, foot = base + page * S.PAGE, base + page * S.PAGE + raw
    struct.pack_into("<IIIH", data, foot, S.SIGNATURE, 3, raw, index)
    struct.pack_into("<H", data, foot + 14, S.crc16(data[start:foot + 14]))


def full_save():
    """Both halves populated: blocks, Hall of Fame, Battle Hall, four recordings, Route Dex."""
    data = bytearray(b"\xff" * S.FLASH)
    for base in (0, S.REGION):
        for off, raw in ((row[2], row[3]) for row in S.LAYOUT):
            data[base + off:base + off + raw] = bytes((off + i) & 0xFF for i in range(raw))
        # A party the tool can read, and a bag whose first slot proves the pocket offset.
        party = base + S.ENTRY["PARTY"][2]
        struct.pack_into("<ii", data, party, 6, 0)
        bag = base + S.ENTRY["BAG"][2]
        struct.pack_into("<HH", data, bag, S.item_id("ITEM_POTION"), 4)
        sign_block(data, base, 0, S.GENERAL_SIZE, 0)
        sign_block(data, base, S.BOXES_OFFSET, S.BOXES_SIZE, 1)
        for i, (_name, page, raw, _pages) in enumerate(S.EXTRA_LAYOUT):
            start = base + page * S.PAGE
            data[start:start + raw] = bytes((i * 37 + j) & 0xFF for j in range(raw))
            struct.pack_into("<I", data, start, 0x12340000 + i)  # the extra-save key
            sign_extra(data, base, i, page, raw)
        start = base + S.ROUTE_DEX_PAGE * S.PAGE
        data[start:start + S.ROUTE_DEX_SIZE] = bytes(S.ROUTE_DEX_SIZE)
        struct.pack_into("<IHHII", data, start, S.ROUTE_DEX_MAGIC, 1, 1008, 42, 9)
        struct.pack_into("<I", data, start + 16 + 4 * 100, 1 << 24)
        struct.pack_into("<H", data, start + S.ROUTE_DEX_SIZE - 2,
                         S.crc16(data[start:start + S.ROUTE_DEX_SIZE - 2]))
    return data


def main():
    rows, extras, consts, text = c_layout()
    assert rows == S.LAYOUT, "the C and Python entry manifests disagree"
    assert extras == S.EXTRA_LAYOUT, "the C and Python extra-page manifests disagree"
    assert consts["SAVE_LAYOUT_NORMAL_SIZE"] == S.GENERAL_SIZE
    assert consts["SAVE_LAYOUT_BOXES_OFFSET"] == S.BOXES_OFFSET
    assert consts["SAVE_LAYOUT_BOXES_SIZE"] == S.BOXES_SIZE
    assert consts["SAVE_LAYOUT_RESERVED_PAGE_START"] == S.RESERVED_PAGES[0]
    assert consts["SAVE_LAYOUT_RESERVED_PAGE_END"] == S.RESERVED_PAGES[1]
    assert consts["SAVE_LAYOUT_ROUTE_DEX_PAGE"] == S.ROUTE_DEX_PAGE
    assert consts["SAVE_LAYOUT_ROUTE_DEX_SIZE"] == S.ROUTE_DEX_SIZE
    assert not S.layout_problems(), S.layout_problems()
    # Every entry has a compile-time size pin, and the content enums that size saved arrays do too.
    pins = re.findall(r"typedef char SaveLayoutCheck_(\w+)\[", text)
    assert len(pins) >= 38 + 6, pins
    assert "MAX_SPECIES == 621" in text and "SEAL_ID_MAX == 81" in text

    data = full_save()
    present, problems = S.verify(data)
    assert (present, problems) == (18, []), (present, problems)
    pockets = S.bag_pockets(data, S.find_party(data, 0)[0])
    assert pockets["items"][0] == S.ENTRY["BAG"][2]
    assert struct.unpack_from("<HH", data, pockets["items"][0]) == (S.item_id("ITEM_POTION"), 4)

    for mutate, needle in (
            (lambda d: d.__setitem__(0x100, d[0x100] ^ 1), "block 0: bad checksum"),
            (lambda d: d.__setitem__(S.BOXES_OFFSET + 9, d[S.BOXES_OFFSET + 9] ^ 1), "block 1: bad checksum"),
            (lambda d: d.__setitem__(35 * S.PAGE + 9, d[35 * S.PAGE + 9] ^ 1), "FRONTIER: bad checksum"),
            (lambda d: d.__setitem__(S.REGION + 42 * S.PAGE + 9, 0), "DL_RECORDINGS_2: bad checksum"),
            (lambda d: d.__setitem__(63 * S.PAGE + 20, 1), "Route Dex: bad checksum"),
            (lambda d: struct.pack_into("<I", d, 35 * S.PAGE + 3732 + 8, 3736), "FRONTIER: footer says size"),
    ):
        broken = bytearray(data)
        mutate(broken)
        problems = S.verify(broken)[1]
        assert any(needle in p for p in problems), (needle, problems)

    # A destroyed sole boxes signature leaves clean pages but nothing loadable.
    broken = bytearray(S.load(os.path.join(HERE, "fixtures", "fixture_field.sav")))
    for base in (0, S.REGION):
        foot = base + S.BOXES_OFFSET + S.BOXES_SIZE - S.BLOCK_FOOTER
        struct.pack_into("<I", broken, foot + 12, 0)
    assert any("no loadable pair" in p for p in S.verify(broken)[1])
    # Table growth and shrinkage are compile-time failures where the tables live.
    table = open(os.path.join(ROOT, "src", "savedata", "save_table.c")).read()
    assert "NELEMS(gSaveTable) == 38" in table and "NELEMS(gExtraSaveTable) == 6" in table
    savedata = open(os.path.join(ROOT, "src", "savedata.c")).read()
    assert savedata.index("SaveData_CheckLayoutDimensions();") < savedata.index("SavePageInfo_Init(saveData->pageInfo);")
    assert "while (page < gSaveTableSize && pageInfo[page].blockID == i)" in savedata

    # The saves in the tree, read only.
    fixtures = ["fixture_field.sav", "eterna_forest_grass.sav"]
    for name in fixtures:
        present, problems = S.verify(S.load(os.path.join(HERE, "fixtures", name)))
        assert present >= 3 and not problems, (name, present, problems)
    print(f"test_save_layout: ok ({len(rows)} entries, {len(extras)} extra pages, {len(pins)} compile-time pins)")


if __name__ == "__main__":
    main()
