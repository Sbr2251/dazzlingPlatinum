#!/usr/bin/env python3
"""Check that every wired Pokemon cry fits one PLAYER_PV heap slot.

The build runs this against the finished SDAT, so the sizes are the ones the
game reads (the JSON only supplies the names and the wiring, in the same
order nitrosfx packed them). Starting a cry clears the assigned player heap
and then allocates, in this order, the species bank, each wave archive the
bank names, and the shared cry sequence. Nothing is assumed to be resident
already: a battle send-out preloads none of it, and the player-heap loads do
not register their addresses, so every cry pays for all three.

The heap model below follows the allocator exactly for a 64-bit port build:

  * the player heap sits behind a 40-byte NNSSndPlayerHeap inside a
    32-byte-aligned block of the main sound heap, which fixes the phase of
    everything after it;
  * NNS_SndHeapCreate spends sizeof(NNSSndHeap) (32), the frame heap spends
    its two heads (72 + 24), and the first section spends 40;
  * each file costs a 96-byte block header plus its size and 32 reserved
    bytes rounded up to 32, and the frame heap rounds the block start up to
    32 as well (the bank really uses its reserved bytes, because loading
    widens its four wave links from 32 to 64 bytes);
  * a wave archive marked for single-wave loading costs its table plus,
    conservatively, every wave in it as a separate allocation, since the
    loader loads the subset the bank's instruments reference.

Exit 1 and name every cry that does not fit, with the bytes it needs and the
bytes the slot has.
"""

import argparse
import json
import struct
import sys

# Sizes of the private allocator structures, checked by compiling them
# against the real headers with the port's defines (u32 is four bytes on
# macOS, iOS and Windows alike).
PLAYER_HEAP_HEAD = 40   # NNSSndPlayerHeap, before the heap region itself
SND_HEAP = 32           # NNSSndHeap
FRAME_HEAP_HEADS = 72 + 24  # NNSiFndHeapHead + NNSiFndFrmHeapHead
SECTION = 40            # NNSSndHeapSection, allocated on create and on clear
BLOCK = 96              # NNSSndHeapBlock, buffer included at offset 96
RESERVED = 32           # RESERVED_AREASIZE in sndarc_loader.c
ALIGN = 32              # HEAP_ALIGN in heap.c
WAVE_ARC = 64           # SNDWaveArc, for the single-load table
SINGLE_LOAD = 1         # NNS_SND_ARC_WAVEARC_SINGLE_LOAD

CRY_PLAYER = "PLAYER_PV"
CRY_SEQUENCE = "SEQ_PV"  # the sequence Sound_PlayPokemonCry starts


def round_up(value, align):
    return (value + align - 1) & ~(align - 1)


class Sdat:
    """The parts of a built SDAT the loader reads: INFO entries and the FAT."""

    def __init__(self, data):
        self.data = data
        if data[:4] != b"SDAT":
            raise ValueError("not an SDAT file")
        self.info = self._u32(24)
        self.fat = self._u32(32)
        if data[self.info:self.info + 4] != b"INFO" or data[self.fat:self.fat + 3] != b"FAT":
            raise ValueError("SDAT has no INFO or FAT block where its header says")
        count = self._u32(self.fat + 8)
        # FAT entries are offset, size and eight spare bytes, as written.
        self.files = [struct.unpack_from("<II", data, self.fat + 12 + 16 * i) for i in range(count)]

    def _u32(self, offset):
        return struct.unpack_from("<I", self.data, offset)[0]

    def entries(self, table):
        """INFO entries for one table (0 seq, 2 bank, 3 wave arc, 4 player).

        Returns a list of byte offsets into the file, with None for the
        empty slots, so a caller can also patch a field in a test copy.
        """
        base = self.info + self._u32(self.info + 8 + 4 * table)
        count = self._u32(base)
        out = []
        for i in range(count):
            offset = self._u32(base + 4 + 4 * i)
            out.append(self.info + offset if offset else None)
        return out

    def file_bytes(self, file_id):
        offset, size = self.files[file_id]
        return self.data[offset:offset + size]

    def file_size(self, file_id):
        if not 0 <= file_id < len(self.files):
            raise ValueError("file id %d is outside the FAT (%d files)" % (file_id, len(self.files)))
        return self.files[file_id][1]


def heap_required(file_sizes):
    """Bytes of heapSize a cold load of these files needs, in order.

    Positions are absolute, counting from the aligned block the main heap
    handed out, because the frame heap aligns real addresses. The heap
    region itself starts PLAYER_HEAP_HEAD bytes in, and its end is rounded
    down to four bytes, which the returned size already allows for.
    """
    pos = PLAYER_HEAP_HEAD + SND_HEAP + FRAME_HEAP_HEADS
    pos += SECTION
    for size in file_sizes:
        pos = round_up(pos, ALIGN)
        pos += BLOCK + round_up(size + RESERVED, ALIGN)
    return round_up(pos, 4) - PLAYER_HEAP_HEAD


def wave_arc_allocations(sdat, entry, name):
    """Allocation sizes (before reserved bytes and headers) for one wave arc."""
    word = struct.unpack_from("<I", sdat.data, entry)[0]
    file_id, flags = word & 0xFFFFFF, word >> 24
    size = sdat.file_size(file_id)
    if not flags & SINGLE_LOAD:
        return [size]
    data = sdat.file_bytes(file_id)
    if data[:4] != b"SWAR" or len(data) < 60:
        raise ValueError("%s is marked single-load but is not a wave archive" % name)
    count = struct.unpack_from("<I", data, 56)[0]
    offsets = [struct.unpack_from("<I", data, 60 + 4 * i)[0] for i in range(count)]
    ends = offsets[1:] + [len(data)]
    return [WAVE_ARC + 8 * count] + [end - start for start, end in zip(offsets, ends)]


def check(sound, sdat):
    """Returns (heap size, [(name, file name, required, [(label, size)])])."""
    players = sound["playerInfo"]
    player_no = next(i for i, p in enumerate(players) if p.get("name") == CRY_PLAYER)
    entry = sdat.entries(4)[player_no]
    if entry is None:
        raise ValueError("%s is missing from the SDAT" % CRY_PLAYER)
    seq_max, _channels, heap_size = struct.unpack_from("<HHI", sdat.data, entry)
    if seq_max < 1:
        raise ValueError("%s has no sequence slots" % CRY_PLAYER)

    seq_entries, bank_entries, wave_entries = sdat.entries(0), sdat.entries(2), sdat.entries(3)
    for label, entries, info in (("sequence", seq_entries, sound["seqInfo"]),
                                 ("bank", bank_entries, sound["bankInfo"]),
                                 ("wave arc", wave_entries, sound["wavarcInfo"])):
        if len(entries) != len(info):
            raise ValueError("the SDAT has %d %s entries and the JSON has %d; they are not the same build"
                             % (len(entries), label, len(info)))

    seq_no = next(i for i, s in enumerate(sound["seqInfo"]) if s.get("name") == CRY_SEQUENCE)
    seq = sound["seqInfo"][seq_no]
    if seq.get("player") != CRY_PLAYER or seq_entries[seq_no] is None:
        raise ValueError("%s is not a %s sequence in the SDAT" % (CRY_SEQUENCE, CRY_PLAYER))
    seq_size = sdat.file_size(struct.unpack_from("<I", sdat.data, seq_entries[seq_no])[0])

    waves_by_name = {w["name"]: i for i, w in enumerate(sound["wavarcInfo"]) if w.get("name")}
    cries = []
    for bank_no, bank in enumerate(sound["bankInfo"]):
        name = bank.get("name") or ""
        if not name.startswith("BANK_PV"):
            continue
        if bank_entries[bank_no] is None:
            raise ValueError("%s is wired in the JSON but missing from the SDAT" % name)
        parts = [("bank " + bank["fileName"],
                  sdat.file_size(struct.unpack_from("<I", sdat.data, bank_entries[bank_no])[0]))]
        # The bank's own wave list in the SDAT drives the load, so read that
        # rather than trusting the JSON copy of it.
        wave_nos = struct.unpack_from("<hhhh", sdat.data, bank_entries[bank_no] + 4)
        for wave_no in wave_nos:
            if wave_no < 0:
                continue
            wave = sound["wavarcInfo"][wave_no]
            if wave_entries[wave_no] is None or waves_by_name.get(wave.get("name")) != wave_no:
                raise ValueError("%s names wave arc %d, which the SDAT does not have" % (name, wave_no))
            for size in wave_arc_allocations(sdat, wave_entries[wave_no], wave["name"]):
                parts.append(("wave " + wave["fileName"], size))
        if len(parts) == 1:
            raise ValueError("%s names no wave archive" % name)
        parts.append(("sequence " + seq["fileName"], seq_size))
        cries.append((name, bank["fileName"], heap_required([size for _label, size in parts]), parts))
    if not cries:
        raise ValueError("no BANK_PV banks are wired, so this check would prove nothing")
    return heap_size, cries


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", required=True, help="pl_sound_data.json, for names and wiring")
    parser.add_argument("--sdat", required=True, help="the built pl_sound_data.sdat")
    parser.add_argument("--stamp", help="write a summary here on success")
    parser.add_argument("--heap-size", type=int,
                        help="check against this slot size instead of the SDAT's (tests)")
    args = parser.parse_args(argv)

    with open(args.json) as f:
        sound = json.load(f)
    with open(args.sdat, "rb") as f:
        sdat = Sdat(f.read())
    heap_size, cries = check(sound, sdat)
    if args.heap_size is not None:
        heap_size = args.heap_size

    over = [c for c in cries if c[2] > heap_size]
    if over:
        print("cry heap: %d of %d wired cries do not fit one %s slot of %d bytes."
              % (len(over), len(cries), CRY_PLAYER, heap_size), file=sys.stderr)
        print("A cry that does not fit plays as silence, because the wave allocation "
              "fails and the sequence never starts.", file=sys.stderr)
        for name, file_name, required, parts in sorted(over, key=lambda c: -c[2]):
            print("  %s (%s): needs %d bytes, the slot has %d (over by %d)"
                  % (name, file_name, required, heap_size, required - heap_size), file=sys.stderr)
            print("      " + ", ".join("%s %d" % part for part in parts)
                  + ", plus %d reserved bytes, a %d-byte block header and 32-byte "
                    "alignment per file, and the heap and section heads" % (RESERVED, BLOCK),
                  file=sys.stderr)
        print("Raise %s heapSize in res/sound/pl_sound_data.json, or shorten the cry."
              % CRY_PLAYER, file=sys.stderr)
        return 1

    worst = max(cries, key=lambda c: c[2])
    summary = ("cry heap: all %d wired cries fit one %s slot of %d bytes; "
               "the largest is %s (%s) at %d bytes\n"
               % (len(cries), CRY_PLAYER, heap_size, worst[0], worst[1], worst[2]))
    sys.stdout.write(summary)
    if args.stamp:
        with open(args.stamp, "w") as f:
            f.write(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
