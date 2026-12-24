#!/usr/bin/env python3
"""Inspect and edit Dazzling Platinum saves (raw 512 KB .sav / save.bin, or a DeSmuME .dsv) for testing.

    save_tool.py info  <save>
    save_tool.py verify <save>   check every block, extra page and Route Dex copy that is present
    save_tool.py edit  <save> -o <out.sav> [--lead SLOT] [--held SLOT:ITEM_X ...] [--give ITEM_X:QTY ...]
                                       [--level LV | --level SLOT:LV ...] [--max-ivs] [--max-pp]

SLOT is 1-6 (party order). --level (test saves only) sets party levels the way the game would have them: the
experience becomes the minimum for that level (the species' growth rate), the party stats are recomputed with the
Gen 4 formula (base stats from res/pokemon/<species>/data.json, the mon's IVs, EVs and nature), HP is full and
the status is cleared and PP are full, so the next level-up or stat recalculation in game keeps them. --max-ivs sets all six IVs
to 31 first (with --level, the stats use them); --max-pp gives every move 3 PP Ups. Edits apply to both save copies and re-sign them (Pokemon checksums, block CRCs).
Item and species names come from generated/items.txt and generated/species.txt; an item's pocket from
res/items/data/<name>.json.
"""
import argparse
import json
import os
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
FLASH = 0x80000
REGION = 0x40000  # primary copy at 0, backup at 0x40000
SIGNATURE = 0x20060623
PAGE = 0x1000
GENERAL_SIZE = 0xCF2C  # general block, footer in its last 20 bytes
BOXES_OFFSET = 0xCF2C
BOXES_SIZE = 0x121E4
BLOCK_FOOTER = 20
CHECK_FOOTER = 16
RESERVED_PAGES = (44, 63)  # pages 44 through 62 in each half have no writer
ROUTE_DEX_PAGE = 63
ROUTE_DEX_SIZE = 4052
ROUTE_DEX_MAGIC = 0x58454452
# The bytes an existing save uses, kept here as well as in src/savedata/save_table.c so the game
# and this tool have to agree before either one trusts an offset. A span is the raw entry plus
# its padding and checksum word, which is why the next entry does not start at raw size.
# (name, block, offset in either half, raw size, span)
LAYOUT = [
    ('SYSTEM', 0, 0x00000, 92, 100),
    ('PLAYER', 0, 0x00064, 44, 52),
    ('PARTY', 0, 0x00098, 1424, 1432),
    ('BAG', 0, 0x00630, 1908, 1916),
    ('VARS_FLAGS', 0, 0x00DAC, 940, 948),
    ('POKETCH', 0, 0x01160, 280, 288),
    ('FIELD_PLAYER_STATE', 0, 0x01280, 160, 168),
    ('POKEDEX', 0, 0x01328, 804, 812),
    ('DAYCARE', 0, 0x01654, 480, 488),
    ('PAL_PAD', 0, 0x0183C, 2176, 2184),
    ('MISC', 0, 0x020C4, 1932, 1940),
    ('FIELD_OVERWORLD_STATE', 0, 0x02858, 5120, 5128),
    ('UNDERGROUND', 0, 0x03C60, 2484, 2492),
    ('REGULATION_BATTLES', 0, 0x0461C, 32, 40),
    ('IMAGE_CLIPS', 0, 0x04644, 2100, 2108),
    ('MAILBOX', 0, 0x04E80, 1120, 1128),
    ('POFFINS', 0, 0x052E8, 800, 808),
    ('RECORD_MIXED_RNG', 0, 0x05610, 264, 272),
    ('JOURNAL', 0, 0x05720, 1120, 1128),
    ('TRAINER_CASE', 0, 0x05B88, 1568, 1576),
    ('GAME_RECORDS', 0, 0x061B0, 444, 452),
    ('SEAL_CASE', 0, 0x06374, 368, 376),
    ('CHATOT', 0, 0x064EC, 1004, 1012),
    ('FRONTIER', 0, 0x068E0, 5672, 5680),
    ('RIBBONS', 0, 0x07F10, 14, 20),
    ('ENCOUNTERS', 0, 0x07F24, 340, 348),
    ('GLOBAL_TRADE', 0, 0x08080, 248, 256),
    ('TV_BROADCAST', 0, 0x08180, 3016, 3024),
    ('RANKINGS', 0, 0x08D50, 3744, 3752),
    ('WIFI_LIST', 0, 0x09BF8, 2240, 2248),
    ('WIFI_HISTORY', 0, 0x0A4C0, 4088, 4096),
    ('MYSTERY_GIFT', 0, 0x0B4C0, 4904, 4912),
    ('PAL_PARK_TRANSFER', 0, 0x0C7F0, 1672, 1680),
    ('LINK_CONTEST_RECORDS', 0, 0x0CE80, 40, 48),
    ('UNLOCKED_EASY_CHAT_WORDS', 0, 0x0CEB0, 8, 16),
    ('EMAIL', 0, 0x0CEC0, 64, 72),
    ('WIFI_PLAZA_QUESTIONS', 0, 0x0CF08, 8, 16),
    ('PC_BOXES', 1, 0x0CF2C, 74184, 74192),
]
# (name, page in either half, raw size, pages owned); the 16-byte check footer follows the raw bytes
EXTRA_LAYOUT = [
    ('HALL_OF_FAME', 32, 10928, 3),
    ('FRONTIER', 35, 3732, 1),
    ('MY_RECORDINGS', 36, 7504, 2),
    ('DL_RECORDINGS_0', 38, 7504, 2),
    ('DL_RECORDINGS_1', 40, 7504, 2),
    ('DL_RECORDINGS_2', 42, 7504, 2),
]
ENTRY = {row[0]: row for row in LAYOUT}
MON_SIZE = 236
POCKETS = [('items', 165), ('keyItems', 50), ('tmHms', 100), ('mail', 12), ('medicine', 40), ('berries', 64),
           ('pokeballs', 15), ('battleItems', 30)]
POCKET_OF = {'POCKET_ITEMS': 'items', 'POCKET_KEY_ITEMS': 'keyItems', 'POCKET_TMHMS': 'tmHms', 'POCKET_MAIL': 'mail',
             'POCKET_MEDICINE': 'medicine', 'POCKET_BERRIES': 'berries', 'POCKET_BALLS': 'pokeballs',
             'POCKET_BATTLE_ITEMS': 'battleItems'}
ORDERS = ['ABCD', 'ABDC', 'ACBD', 'ACDB', 'ADBC', 'ADCB', 'BACD', 'BADC', 'BCAD', 'BCDA', 'BDAC', 'BDCA',
          'CABD', 'CADB', 'CBAD', 'CBDA', 'CDAB', 'CDBA', 'DABC', 'DACB', 'DBAC', 'DBCA', 'DCAB', 'DCBA']


def names(path):
    return [l.strip() for l in open(os.path.join(ROOT, path)) if l.strip()]


ITEMS = names('generated/items.txt')
SPECIES = names('generated/species.txt')
MOVES = names('generated/moves.txt')


def item_id(name):
    name = name if name.startswith('ITEM_') else 'ITEM_' + name.upper()
    return ITEMS.index(name)


def item_name(i):
    return ITEMS[i] if 0 <= i < len(ITEMS) else f'item {i}'


def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def prng_xor(data, seed):
    out = bytearray(data)
    for i in range(0, len(out), 2):
        seed = (0x41C64E6D * seed + 0x6073) & 0xFFFFFFFF
        w = struct.unpack_from('<H', out, i)[0] ^ (seed >> 16)
        struct.pack_into('<H', out, i, w)
    return out


class Mon:
    def __init__(self, raw):
        self.pid, _, self.checksum = struct.unpack_from('<IHH', raw, 0)
        blocks = prng_xor(raw[8:136], self.checksum)
        order = ORDERS[((self.pid >> 13) & 31) % 24]
        self.blocks = {order[i]: bytearray(blocks[i * 32:(i + 1) * 32]) for i in range(4)}
        self.party = prng_xor(raw[136:MON_SIZE], self.pid)
        self.head = bytearray(raw[0:8])

    def valid(self):
        data = b''.join(self.blocks[c] for c in 'ABCD')
        return self.pid != 0 and sum(struct.unpack('<64H', data)) & 0xFFFF == self.checksum

    species = property(lambda s: struct.unpack_from('<H', s.blocks['A'], 0)[0])

    def set_level(self, level, max_ivs=False, max_pp=False):
        """Sets exp (block A), optionally IVs (block B), and the party level/stats/HP (party block)."""
        sp = SPECIES[self.species][len('SPECIES_'):].lower()
        data = json.load(open(os.path.join(ROOT, 'res/pokemon', sp, 'data.json')))
        struct.pack_into('<I', self.blocks['A'], 8, exp_for_level(data['exp_rate'], level))
        iv_word = struct.unpack_from('<I', self.blocks['B'], 16)[0]
        if max_ivs:
            iv_word = (iv_word & 0xC0000000) | 0x3FFFFFFF
            struct.pack_into('<I', self.blocks['B'], 16, iv_word)
        ivs = [(iv_word >> (5 * i)) & 31 for i in range(6)]          # hp atk def spe spa spd
        evs = list(self.blocks['A'][16:22])                            # hp atk def spe spa spd
        b = data['base_stats']
        base = [b['hp'], b['attack'], b['defense'], b['speed'], b['special_attack'], b['special_defense']]
        nature = self.pid % 25
        up, down = nature // 5, nature % 5                             # over atk def spe spa spd
        stats = []
        for i in range(6):
            core = (2 * base[i] + ivs[i] + evs[i] // 4) * level // 100
            if i == 0:
                stats.append(1 if self.species == SPECIES.index('SPECIES_SHEDINJA') else core + level + 10)
                continue
            v = core + 5
            if up != down:
                if i - 1 == up:
                    v = v * 110 // 100
                elif i - 1 == down:
                    v = v * 90 // 100
            stats.append(v)
        # PP back to full (base PP from res/moves/<move>/data.json, +20% per PP Up)
        moves = struct.unpack_from('<4H', self.blocks['B'], 0)
        for i, mv in enumerate(moves):
            if mv:
                if max_pp:
                    self.blocks['B'][12 + i] = 3
                base_pp = json.load(open(os.path.join(ROOT, 'res/moves', MOVES[mv][len('MOVE_'):].lower(),
                                                      'data.json')))['pp']
                self.blocks['B'][8 + i] = base_pp * (5 + self.blocks['B'][12 + i]) // 5
        struct.pack_into('<I', self.party, 0, 0)                       # status
        self.party[4] = level
        # party layout: hp, max hp, atk, def, speed, sp atk, sp def
        struct.pack_into('<7H', self.party, 6, stats[0], stats[0], stats[1], stats[2], stats[3], stats[4], stats[5])
    held = property(lambda s: struct.unpack_from('<H', s.blocks['A'], 2)[0])
    level = property(lambda s: s.party[4])

    def set_held(self, item):
        struct.pack_into('<H', self.blocks['A'], 2, item)

    def encode(self):
        data = b''.join(self.blocks[c] for c in 'ABCD')
        self.checksum = sum(struct.unpack('<64H', data)) & 0xFFFF
        struct.pack_into('<H', self.head, 6, self.checksum)
        order = ORDERS[((self.pid >> 13) & 31) % 24]
        shuffled = b''.join(self.blocks[order[i]] for i in range(4))
        return bytes(self.head) + bytes(prng_xor(shuffled, self.checksum)) + bytes(prng_xor(self.party, self.pid))


def exp_for_level(rate, n):
    """Minimum experience for level n (Gen 4 growth rates, as in src/pokemon.c's tables)."""
    if n <= 1:
        return 0
    if rate == 'EXP_RATE_FAST':
        return 4 * n ** 3 // 5
    if rate == 'EXP_RATE_MEDIUM_FAST':
        return n ** 3
    if rate == 'EXP_RATE_MEDIUM_SLOW':
        return 6 * n ** 3 // 5 - 15 * n ** 2 + 100 * n - 140
    if rate == 'EXP_RATE_SLOW':
        return 5 * n ** 3 // 4
    if rate == 'EXP_RATE_ERRATIC':
        if n <= 50:
            return n ** 3 * (100 - n) // 50
        if n <= 68:
            return n ** 3 * (150 - n) // 100
        if n <= 98:
            return n ** 3 * ((1911 - 10 * n) // 3) // 500
        return n ** 3 * (160 - n) // 100
    if rate == 'EXP_RATE_FLUCTUATING':
        if n <= 15:
            return n ** 3 * ((n + 1) // 3 + 24) // 50
        if n <= 36:
            return n ** 3 * (n + 14) // 50
        return n ** 3 * (n // 2 + 32) // 50
    raise SystemExit(f'unknown growth rate {rate}')


def load(path):
    data = open(path, 'rb').read()
    if data.endswith(b'|-DESMUME SAVE-|'):
        data = data[:-122]
    data = bytearray(data[:FLASH].ljust(FLASH, b'\xff'))
    return data


def regions(data):
    out = []
    for base in (0, REGION):
        foot = base + GENERAL_SIZE - 20
        counter, _, size, sig = struct.unpack_from('<IIII', data, foot)
        if sig == SIGNATURE and size == GENERAL_SIZE:
            ok = crc16(data[base:foot]) == struct.unpack_from('<H', data, foot + 18)[0]
            out.append((base, counter, ok))
    return out


def find_party(data, base):
    off = base + ENTRY['PARTY'][2]
    cap, count = struct.unpack_from('<ii', data, off)
    if cap != 6 or not 0 <= count <= 6 or (count and not Mon(data[off + 8:off + 8 + MON_SIZE]).valid()):
        raise SystemExit(f'no party found in the copy at {base:#x}')
    return off, count


def bag_pockets(data, party_off):
    # The bag follows the party's packed span, padding included, not its raw struct.
    off = party_off + ENTRY['PARTY'][4]
    pockets = {}
    for name, n in POCKETS:
        pockets[name] = (off, n)
        off += 4 * n
    return pockets


def layout_problems():
    """Arithmetic of the manifest itself: order, padding, footers and page budgets."""
    problems, offset = [], 0
    if len(LAYOUT) != 38:
        problems.append(f'{len(LAYOUT)} entries, not 38')
    for i, (name, block, off, raw, span) in enumerate(LAYOUT):
        if span != raw + 4 - raw % 4 + 4:
            problems.append(f'{name}: span {span} does not follow from raw size {raw}')
        if off != offset:
            problems.append(f'{name}: offset {off:#x}, the entries before it end at {offset:#x}')
        offset += span
        if i + 1 < len(LAYOUT) and block != LAYOUT[i + 1][1]:
            if offset != GENERAL_SIZE - BLOCK_FOOTER:
                problems.append(f'normal footer at {offset:#x}, not {GENERAL_SIZE - BLOCK_FOOTER:#x}')
            offset += BLOCK_FOOTER
    if offset != BOXES_OFFSET + BOXES_SIZE - BLOCK_FOOTER:
        problems.append(f'boxes footer at {offset:#x}, not {BOXES_OFFSET + BOXES_SIZE - BLOCK_FOOTER:#x}')
    if BOXES_OFFSET + BOXES_SIZE > 32 * PAGE:
        problems.append('the boxes block runs past page 32')
    for i, (name, page, raw, pages) in enumerate(EXTRA_LAYOUT):
        end = page * PAGE + raw + CHECK_FOOTER
        if end > (page + pages) * PAGE:
            problems.append(f'{name}: raw bytes and footer end at {end:#x}, past its pages')
        if page + pages > RESERVED_PAGES[0]:
            problems.append(f'{name}: pages run into the reserved pages')
        if i + 1 < len(EXTRA_LAYOUT) and page + pages > EXTRA_LAYOUT[i + 1][1]:
            problems.append(f'{name}: pages overlap {EXTRA_LAYOUT[i + 1][0]}')
    if RESERVED_PAGES != (44, 63) or ROUTE_DEX_PAGE != 63 or ROUTE_DEX_SIZE > PAGE:
        problems.append('the reserved pages or the Route Dex page moved')
    return problems


def verify(data):
    """Check the copies that are present in both halves, with this file's own CRC.

    An erased block or a page nobody has written yet is absent rather than corrupt. A signature
    or magic that is present has to carry the right size, id and checksum, and the size it may
    carry comes from the manifest rather than from the file.
    """
    problems = layout_problems()
    present = 0
    valid_blocks = {0: [], 1: []}
    for half, base in enumerate((0, REGION)):
        for block, (off, size) in enumerate(((0, GENERAL_SIZE), (BOXES_OFFSET, BOXES_SIZE))):
            foot = base + off + size - BLOCK_FOOTER
            _, _, got, sig = struct.unpack_from('<IIII', data, foot)
            if sig != SIGNATURE:
                continue
            present += 1
            if got != size or data[foot + 16] != block:
                problems.append(f'half {half} block {block}: footer says size {got:#x}, id {data[foot + 16]}')
            elif crc16(data[base + off:foot]) != struct.unpack_from('<H', data, foot + 18)[0]:
                problems.append(f'half {half} block {block}: bad checksum')
            else:
                valid_blocks[block].append((half, struct.unpack_from('<I', data, foot)[0]))
        for i, (name, page, raw, _pages) in enumerate(EXTRA_LAYOUT):
            start, foot = base + page * PAGE, base + page * PAGE + raw
            sig, _, got = struct.unpack_from('<III', data, foot)
            if sig != SIGNATURE:
                continue
            present += 1
            ident, crc = struct.unpack_from('<HH', data, foot + 12)
            if got != raw or ident != i:
                problems.append(f'half {half} {name}: footer says size {got}, id {ident}')
            if crc16(data[start:foot + 14]) != crc:
                problems.append(f'half {half} {name}: bad checksum')
        start = base + ROUTE_DEX_PAGE * PAGE
        if struct.unpack_from('<I', data, start)[0] == ROUTE_DEX_MAGIC:
            present += 1
            version, slots = struct.unpack_from('<HH', data, start + 4)
            if (version, slots) != (1, 1008):
                problems.append(f'half {half} Route Dex: version {version}, {slots} slots')
            if crc16(data[start:start + ROUTE_DEX_SIZE - 2]) != struct.unpack_from('<H', data, start + ROUTE_DEX_SIZE - 2)[0]:
                problems.append(f'half {half} Route Dex: bad checksum')
    if present and not (valid_blocks[0] and valid_blocks[1]):
        # One copy of each block is enough, and extras may be absent, but a file with no
        # usable normal or boxes block cannot load however clean its remaining pages are.
        problems.append('no loadable pair: '
                        + ', '.join(f"block {b} valid in {valid_blocks[b] or 'neither half'}" for b in (0, 1)))
    if len(valid_blocks[0]) == 1 and len(valid_blocks[1]) == 2 and valid_blocks[0][0][1] not in {c for _, c in valid_blocks[1]}:
        problems.append('no loadable pair: the sole normal generation matches neither boxes copy')
    return present, problems


def info(data):
    for base, counter, ok in regions(data):
        print(f'copy at {base:#07x}: save counter {counter}, checksum {"OK" if ok else "BAD"}')
        party, count = find_party(data, base)
        for i in range(count):
            m = Mon(data[party + 8 + i * MON_SIZE:party + 8 + (i + 1) * MON_SIZE])
            print(f'  {i + 1}. {SPECIES[m.species]:22s} Lv{m.level:3d}  holds {item_name(m.held) if m.held else "-"}')
        pockets = bag_pockets(data, party)
        for name in ('keyItems', 'items'):
            off, n = pockets[name]
            got = [(item_name(i), q) for i, q in (struct.unpack_from('<HH', data, off + 4 * k) for k in range(n)) if i]
            interesting = [f'{a} x{q}' for a, q in got if name == 'keyItems' or a.endswith('ITE') or 'STONE' in a]
            print(f'  {name}: {", ".join(interesting) or "-"}')


def edit(data, lead, held, give, levels=(), max_ivs=False, max_pp=False):
    for base, _, _ in regions(data):
        party, count = find_party(data, base)
        mons = [data[party + 8 + i * MON_SIZE:party + 8 + (i + 1) * MON_SIZE] for i in range(count)]
        if lead and lead <= count:      # (an older backup copy can hold a shorter party)
            mons.insert(0, mons.pop(lead - 1))
        for slot, level in levels:
            for k in (range(count) if slot == 0 else [slot - 1]):
                m = Mon(mons[k]); m.set_level(level, max_ivs, max_pp); mons[k] = m.encode()
        for slot, item in held:
            m = Mon(mons[slot - 1]); m.set_held(item); mons[slot - 1] = m.encode()
        for i, raw in enumerate(mons):
            data[party + 8 + i * MON_SIZE:party + 8 + (i + 1) * MON_SIZE] = raw
        pockets = bag_pockets(data, party)
        for item, qty in give:
            stem = ITEMS[item][5:].lower()
            pocket = POCKET_OF[json.load(open(os.path.join(ROOT, 'res/items/data', stem + '.json')))['fieldPocket']]
            off, n = pockets[pocket]
            slots = [struct.unpack_from('<HH', data, off + 4 * k) for k in range(n)]
            k = next((k for k, (i, _) in enumerate(slots) if i == item), None)
            if k is None:
                k = next(k for k, (i, _) in enumerate(slots) if i == 0)
            struct.pack_into('<HH', data, off + 4 * k, item, qty)
        foot = base + GENERAL_SIZE - 20
        struct.pack_into('<H', data, foot + 18, crc16(data[base:foot]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['info', 'edit', 'verify'])
    ap.add_argument('save')
    ap.add_argument('-o', '--out')
    ap.add_argument('--lead', type=int)
    ap.add_argument('--held', action='append', default=[])
    ap.add_argument('--give', action='append', default=[])
    ap.add_argument('--level', action='append', default=[], help='LV (whole party) or SLOT:LV')
    ap.add_argument('--max-ivs', action='store_true')
    ap.add_argument('--max-pp', action='store_true', help='with --level: 3 PP Ups on every move')
    a = ap.parse_args()
    data = load(a.save)
    if a.cmd == 'info':
        info(data)
        return
    if a.cmd == 'verify':
        present, problems = verify(data)
        for problem in problems:
            print(problem)
        print(f'{a.save}: {present} present copies checked, {len(problems)} problem(s)')
        sys.exit(1 if problems else 0)
    if not a.out:
        sys.exit('edit needs -o')
    held = [(int(s), item_id(i)) for s, i in (h.split(':') for h in a.held)]
    give = [(item_id(i), int(q)) for i, q in (g.split(':') for g in a.give)]
    levels = [(0, int(l)) if ':' not in l else tuple(int(v) for v in l.split(':')) for l in a.level]
    edit(data, a.lead, held, give, levels, a.max_ivs, a.max_pp)
    open(a.out, 'wb').write(data)
    info(data)


if __name__ == '__main__':
    main()
