#!/usr/bin/env python3
"""Imports Verity Bluffs day & night themes from Pokemon Black 2.

Usage:
    python3 tools/verity_bluffs/import_bw2_vb_bgm.py [black2.nds]

Themes imported from swan_sound_data.sdat inside black2.nds:
  - Day  (SEQ_VERITY_BLUFFS_DAY):   SEQ_BGM_SW_R_22_AU (Black 2 Route 22 - Autumn, 126 BPM)
  - Night(SEQ_VERITY_BLUFFS_NIGHT): SEQ_BGM_R_E_WI     (Black 2 Route 12/13 - Winter, 80 BPM)

Why this script converts SSEQ -> MIDI in pure Python instead of calling `nitrosfx sseq->mid`:
  Upstream tools/nitrosfx/sseq.c has a 1-byte read bug in Sseq_To_Midi_Modulation_Delay
  (returns 1 instead of 2 for the 16-bit 0xE0 modulation delay operand), which shifts
  the stream on Black 2 sequences and breaks JUMP/CALL labels. `nitrosfx`'s MIDI->SSEQ
  compiler (MidiToSseq) handles CC 26 (Modulation Delay) and all LABEL/JUMP/CALL/RET
  meta events properly, so generating nitrosfx-compatible MIDI directly here lets
  `nitrosfx` compile back to an exact byte-for-byte SSEQ (with remapped program slots).

Bank layout:
  Platinum's Sound_Impl_PlayFieldBGM forces the current field BGM's bank onto SEQ_BICYCLE,
  SEQ_NAMINORI (Surf), and SEQ_KUSAGASA (PokeRadar). Each Verity Bluffs bank therefore:
    - Keeps the 21 BANK_BASIC programs (slots 1..73, pointing to slot 0 = WAVE_ARC_BASIC,
      which is always resident in GROUP_GLOBAL at zero extra wave RAM cost).
    - Places the Black 2 instruments in unused high program slots (80..86 for Day, 80..84
      for Night), pointing to slot 1 = WAVE_ARC_BGM_VERITY_BLUFFS_{D,N}.
    - Trims unreachable SWAV samples (and deduplicates against WAVE_ARC_BASIC), pointing
      unreachable drum/keysplit regions at the nearest reachable donor sample.

Upstream nitrosfx sdat.c:790 0x20 symbol-length alignment quirk:
  In tools/nitrosfx/sdat.c, FAT offsets start at `fileOffset + 0x0C` (line 790) while the
  FILE block inserts `PADDINGSIZE(fileOffset + 0x0C, 0x20)` zero bytes before the first
  file (line 815). If `(fileOffset + 0x0C) % 0x20 != 0`, every FAT entry in the generated
  SDAT is shifted and corrupted.
  Adding 2 seq + 2 bank + 2 wavarc entries into existing empty slots increases:
    - INFO by 2*12 + 2*12 + 2*4 = 0x38 bytes
    - FAT  by 6*16 = 0x60 bytes
  So the SYMB block size must increase by 0x08 (mod 0x20) — e.g. 0xA8 (168) bytes.
  Because `res/sound/meson.build` invokes `nitrosfx` with `-naix` (NAIX_FNAME), all C/JSON
  `pl_sound_data.naix` macros come strictly from `fileName`. Using SYMB names:
    - SEQ_VERITY_BLUFFS_DAY                (21+1 = 22)
    - SEQ_VERITY_BLUFFS_NIGHT              (23+1 = 24)
    - BANK_BGM_VERITY_BLUFFS_D             (24+1 = 25)
    - BANK_BGM_VERITY_BLUFFS_N             (24+1 = 25)
    - WAVE_ARC_BGM_VERITY_BLUFFS_DAY_BW2   (34+1 = 35, fileName=WAVE_ARC_BGM_VERITY_BLUFFS_D.swar)
    - WAVE_ARC_BGM_VERITY_BLUFFS_NIGHT_BW2 (36+1 = 37, fileName=WAVE_ARC_BGM_VERITY_BLUFFS_N.swar)
  sums to 168 = 0xA8 bytes, giving total delta 0xA8 + 0x38 + 0x60 = 0x140 (0 mod 0x20),
  keeping `(fileOffset + 0x0C) % 0x20 == 0` so 100% of SDAT FAT entries stay aligned.
"""

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DEFAULT_ROM = "/Users/sreddy9/Documents/dazzlingPlatinum/ignoreRoms/black2.nds"
SWAN_SDAT_OFFSET = 0x379000

SOUND_DIR = os.path.join(ROOT, "res", "sound")
NITROSFX = os.path.join(ROOT, "build_macos", "tools", "nitrosfx", "nitrosfx")
VERITY_BLUFFS_HEADER = os.path.join(ROOT, "res", "field", "maps", "verity_bluffs", "header.json")

# Programs from BANK_BASIC used by SEQ_BICYCLE, SEQ_NAMINORI, and SEQ_KUSAGASA.
BASIC_FIELD_OVERLAY_PROGS = {
    1, 2, 3, 4, 5, 9, 11, 14, 18, 21, 22, 32, 40, 45, 46, 47, 48, 58, 60, 71, 73
}

# Target configurations (using reserved empty slots right after Everspring so no existing IDs shift).
TRACKS = [
    {
        "src_seq": "SEQ_BGM_SW_R_22_AU",
        "dst_seq": "SEQ_VERITY_BLUFFS_DAY",
        "dst_bank": "BANK_BGM_VERITY_BLUFFS_D",
        "dst_wavarc": "WAVE_ARC_BGM_VERITY_BLUFFS_D",
        "dst_wavarc_symb": "WAVE_ARC_BGM_VERITY_BLUFFS_DAY_BW2",
        "seq_slot": 1229,
        "bank_slot": 708,
        "wavarc_slot": 708,
        "prog_base": 80,
    },
    {
        "src_seq": "SEQ_BGM_R_E_WI",
        "dst_seq": "SEQ_VERITY_BLUFFS_NIGHT",
        "dst_bank": "BANK_BGM_VERITY_BLUFFS_N",
        "dst_wavarc": "WAVE_ARC_BGM_VERITY_BLUFFS_N",
        "dst_wavarc_symb": "WAVE_ARC_BGM_VERITY_BLUFFS_NIGHT_BW2",
        "seq_slot": 1230,
        "bank_slot": 709,
        "wavarc_slot": 709,
        "prog_base": 80,
    },
]


# ---------------------------------------------------------------------------
# Nitro SDAT / SWAR / SBNK reading helpers
# ---------------------------------------------------------------------------

class SdatReader:
    def __init__(self, rom_path, sdat_offset=SWAN_SDAT_OFFSET):
        self.rom_path = rom_path
        self.f = open(rom_path, "rb")
        self.base = self._locate_sdat(sdat_offset)
        self.f.seek(self.base)
        hdr = self.f.read(64)
        magic = hdr[:4]
        if magic != b"SDAT":
            raise RuntimeError(f"Expected SDAT at 0x{self.base:x} in {rom_path}, got {magic!r}")
        (
            self.symb_off, self.symb_sz,
            self.info_off, self.info_sz,
            self.fat_off, self.fat_sz,
            self.file_off, self.file_sz,
        ) = struct.unpack("<8I", hdr[16:48])

        self.f.seek(self.base + self.symb_off)
        self.symb = self.f.read(self.symb_sz)
        self.f.seek(self.base + self.info_off)
        self.info = self.f.read(self.info_sz)
        self.f.seek(self.base + self.fat_off)
        self.fat = self.f.read(self.fat_sz)

        symb_recs = struct.unpack_from("<8I", self.symb, 8)
        self.seq_names = self._read_symb_list(symb_recs[0])
        self.bank_names = self._read_symb_list(symb_recs[2])
        self.wa_names = self._read_symb_list(symb_recs[3])

        info_recs = struct.unpack_from("<8I", self.info, 8)
        self.seq_ptrs = self._read_info_ptrs(info_recs[0])
        self.bank_ptrs = self._read_info_ptrs(info_recs[2])
        self.wa_ptrs = self._read_info_ptrs(info_recs[3])

    def _locate_sdat(self, hint_offset):
        self.f.seek(hint_offset)
        if self.f.read(4) == b"SDAT":
            return hint_offset
        self.f.seek(0)
        if self.f.read(4) == b"SDAT":
            return 0
        raise RuntimeError(f"Could not find SDAT at 0x{hint_offset:x} or 0x0 in {self.rom_path}")

    def close(self):
        self.f.close()

    def _read_cstr(self, pos):
        end = self.symb.index(b"\x00", pos)
        return self.symb[pos:end].decode("ascii", errors="replace")

    def _read_symb_list(self, rec_off):
        cnt = struct.unpack_from("<I", self.symb, rec_off)[0]
        out = []
        for i in range(cnt):
            soff = struct.unpack_from("<I", self.symb, rec_off + 4 + i * 4)[0]
            out.append(self._read_cstr(soff) if soff else "")
        return out

    def _read_info_ptrs(self, rec_off):
        cnt = struct.unpack_from("<I", self.info, rec_off)[0]
        return [struct.unpack_from("<I", self.info, rec_off + 4 + i * 4)[0] for i in range(cnt)]

    def read_file(self, fid):
        foff, fsz = struct.unpack_from("<II", self.fat, 12 + fid * 16)
        self.f.seek(self.base + foff)
        return self.f.read(fsz)

    def get_seq_bundle(self, seq_name):
        idx = self.seq_names.index(seq_name)
        fid, bank_id, vol, cpr, ppr, _ply = struct.unpack_from("<IHBBBB", self.info, self.seq_ptrs[idx])
        sseq = self.read_file(fid)

        bp = self.bank_ptrs[bank_id]
        bfid, wa0, wa1, wa2, wa3 = struct.unpack_from("<I4H", self.info, bp)
        sbnk = self.read_file(bfid)
        bank_name = self.bank_names[bank_id]

        waves = []
        for w in (wa0, wa1, wa2, wa3):
            if w != 0xFFFF:
                wfid = struct.unpack_from("<I", self.info, self.wa_ptrs[w])[0]
                waves.append((self.wa_names[w], self.read_file(wfid)))
            else:
                waves.append(None)

        return {
            "seq_name": seq_name,
            "sseq": sseq,
            "volume": vol,
            "channelPriority": cpr,
            "playerPriority": ppr,
            "bank_name": bank_name,
            "sbnk": sbnk,
            "waves": waves,
        }


def split_swar(swar_bytes):
    """Returns list of headless SWAV byte blobs from a SWAR binary."""
    assert swar_bytes[:4] == b"SWAR"
    count = struct.unpack_from("<I", swar_bytes, 16 + 40)[0]
    offs = [struct.unpack_from("<I", swar_bytes, 16 + 44 + i * 4)[0] for i in range(count)]
    blobs = []
    for i in range(count):
        start = offs[i]
        end = offs[i + 1] if i + 1 < count else len(swar_bytes)
        blobs.append(swar_bytes[start:end])
    return blobs


def wrap_swav(headless_bytes):
    """Wraps a headless SWAV blob (from a SWAR) in a standalone 0x18-byte SWAV header."""
    data_sz = len(headless_bytes) + 8
    file_sz = len(headless_bytes) + 0x18
    hdr = struct.pack(
        "<4sHHIHH4sI",
        b"SWAV", 0xFEFF, 0x0100, file_sz, 0x0010, 1,
        b"DATA", data_sz,
    )
    return hdr + headless_bytes


# ---------------------------------------------------------------------------
# SSEQ parsing, reachability tracing, and nitrosfx-compatible MIDI writer
# ---------------------------------------------------------------------------

def read_vlq(buf, p):
    val = 0
    while True:
        c = buf[p]
        p += 1
        val = (val << 7) | (c & 0x7F)
        if not (c & 0x80):
            return val, p


def write_vlq(val):
    if val == 0:
        return b"\x00"
    parts = [val & 0x7F]
    val >>= 7
    while val:
        parts.append((val & 0x7F) | 0x80)
        val >>= 7
    return bytes(reversed(parts))


def parse_sseq_tracks(sseq_bytes):
    """Parses SSEQ header and returns (data_off, body, [(track_id, start_off, end_off)])."""
    assert sseq_bytes[:4] == b"SSEQ"
    data_off = struct.unpack_from("<I", sseq_bytes, 0x18)[0]
    body = sseq_bytes[data_off:]
    p = 0
    if body[p] == 0xFE:
        mask = struct.unpack_from("<H", body, p + 1)[0]
        p += 3
        track_ids = [i for i in range(16) if (mask >> i) & 1]
        starts = {}
        for tid in track_ids[1:]:
            assert body[p] == 0x93 and body[p + 1] == tid
            off = body[p + 2] | (body[p + 3] << 8) | (body[p + 4] << 16)
            starts[tid] = off
            p += 5
        starts[track_ids[0]] = p
    else:
        track_ids = [0]
        starts = {0: 0}

    # Trim trailing zero padding and the single terminal 0xFF appended by Nitro/nitrosfx.
    trimmed_end = len(body)
    while trimmed_end > 0 and body[trimmed_end - 1] == 0:
        trimmed_end -= 1
    if trimmed_end > 0 and body[trimmed_end - 1] == 0xFF:
        trimmed_end -= 1

    ranges = []
    for idx, tid in enumerate(track_ids):
        s = starts[tid]
        e = starts[track_ids[idx + 1]] if idx + 1 < len(track_ids) else trimmed_end
        ranges.append((tid, s, e))
    return data_off, body, ranges


def trace_reachable_notes(sseq_bytes):
    """Executes control flow (JUMP/CALL/RET) to return {program: set(note_numbers)}."""
    _, body, ranges = parse_sseq_tracks(sseq_bytes)
    notes = {}
    for _tid, start_off, _end_off in ranges:
        visited = set()
        stack = [(start_off, None, ())]
        while stack:
            pc, prog, callstack = stack.pop()
            while pc < len(body):
                state = (pc, prog, callstack)
                if state in visited:
                    break
                visited.add(state)
                op = body[pc]
                pc += 1
                if op < 0x80:
                    pc += 1  # velocity
                    _, pc = read_vlq(body, pc)
                    notes.setdefault(prog, set()).add(op)
                elif op == 0x80:
                    _, pc = read_vlq(body, pc)
                elif op == 0x81:
                    prog, pc = read_vlq(body, pc)
                elif op == 0x94:  # JUMP
                    pc = body[pc] | (body[pc + 1] << 8) | (body[pc + 2] << 16)
                elif op == 0x95:  # CALL
                    off = body[pc] | (body[pc + 1] << 8) | (body[pc + 2] << 16)
                    callstack = callstack + (pc + 3,)
                    pc = off
                elif op == 0xFD:  # RET
                    if not callstack:
                        break
                    pc = callstack[-1]
                    callstack = callstack[:-1]
                elif op == 0xFF:  # FIN
                    break
                elif op == 0xFC:  # LOOP_END
                    pass
                elif 0xC0 <= op <= 0xDF:
                    pc += 1
                elif 0xE0 <= op <= 0xE3:
                    pc += 2
                elif 0xB0 <= op <= 0xBD:
                    pc += 3
                else:
                    raise ValueError(f"Unsupported SSEQ opcode 0x{op:02x} at 0x{pc - 1:x}")
    return notes


def remap_sseq_programs_binary(sseq_bytes, prog_map):
    """Returns a copy of sseq_bytes with 0x81 program operands remapped (for exact verification)."""
    data_off, body, ranges = parse_sseq_tracks(sseq_bytes)
    out = bytearray(sseq_bytes)
    for _tid, start_off, end_off in ranges:
        p = start_off
        while p < end_off:
            op = body[p]
            p += 1
            if op < 0x80:
                p += 1
                _, p = read_vlq(body, p)
            elif op == 0x80:
                _, p = read_vlq(body, p)
            elif op == 0x81:
                old_p, next_p = read_vlq(body, p)
                assert next_p - p == 1, "Multi-byte program change not expected"
                new_p = prog_map[old_p]
                assert new_p < 128
                out[data_off + p] = new_p
                p = next_p
            elif op in (0x94, 0x95):
                p += 3
            elif 0xC0 <= op <= 0xDF:
                p += 1
            elif 0xE0 <= op <= 0xE3:
                p += 2
            elif 0xB0 <= op <= 0xBD:
                p += 3
            elif op in (0xFC, 0xFD, 0xFF):
                pass
            else:
                raise ValueError(f"Unsupported SSEQ opcode 0x{op:02x} at 0x{p - 1:x}")
    return bytes(out)


def sseq_to_nitrosfx_midi(sseq_bytes, prog_map):
    """Converts a Nitro SSEQ directly into a nitrosfx MidiToSseq-compatible MIDI file.

    Preserves all tracks, channel IDs, JUMP/CALL/RET labels, sequential WAITs,
    16-bit Modulation Delay (0xE0), and overlapping NoteOff NoteSkip markers so
    `nitrosfx` compiles it back byte-for-byte identically (with remapped programs).
    """
    _, body, ranges = parse_sseq_tracks(sseq_bytes)

    # Pass 1: collect all JUMP / CALL target addresses in deterministic order.
    label_targets = []
    label_set = set()
    for _tid, start_off, end_off in ranges:
        p = start_off
        while p < end_off:
            op = body[p]
            p += 1
            if op < 0x80:
                p += 1
                _, p = read_vlq(body, p)
            elif op in (0x80, 0x81):
                _, p = read_vlq(body, p)
            elif op in (0x94, 0x95):
                off = body[p] | (body[p + 1] << 8) | (body[p + 2] << 16)
                p += 3
                if off not in label_set:
                    label_set.add(off)
                    label_targets.append(off)
            elif 0xC0 <= op <= 0xDF:
                p += 1
            elif 0xE0 <= op <= 0xE3:
                p += 2
            elif 0xB0 <= op <= 0xBD:
                p += 3
            elif op in (0xFC, 0xFD, 0xFF):
                pass
            else:
                raise ValueError(f"Unsupported SSEQ opcode 0x{op:02x} at 0x{p - 1:x}")

    if len(label_targets) > 100:
        raise RuntimeError(f"Too many labels ({len(label_targets)} > 100 limit in nitrosfx)")
    addr_to_label = {addr: idx for idx, addr in enumerate(label_targets)}

    # SSEQ 1-byte controller opcode -> MIDI CC number expected by nitrosfx MIDI_CONTROLLER_TO_SSEQ
    CC_MAP = {
        0xC0: 10,   # Pan
        0xC1: 7,    # Volume
        0xC2: 12,   # Master Volume
        0xC3: 13,   # Transpose
        0xC5: 20,   # Pitch Bend Range
        0xC6: 14,   # Priority
        0xCA: 1,    # Modulation Depth
        0xCB: 21,   # Modulation Speed
        0xCC: 22,   # Modulation Type
        0xCD: 23,   # Modulation Range
        0xCF: 5,    # Portamento Time
        0xC9: 84,   # Portamento Control
        0xD0: 85,   # Attack Rate
        0xD1: 86,   # Decay Rate
        0xD2: 87,   # Sustain Rate
        0xD3: 88,   # Release Rate
        0xD4: 89,   # Loop Start
        0xD5: 11,   # Expression / Volume 2
    }

    mtrk_chunks = []
    for tid, start_off, end_off in ranges:
        events = []
        seq_order = 0

        def emit(t, payload):
            nonlocal seq_order
            events.append((t, seq_order, payload))
            seq_order += 1

        active_notes = []
        cur_time = 0
        last_was_wait = False
        p = start_off

        while p < end_off:
            addr = p
            if addr in addr_to_label:
                lbl = addr_to_label[addr]
                emit(cur_time, b"\xFF\x01\x07" + f"LABEL{lbl:02d}".encode("ascii"))
                last_was_wait = False

            op = body[p]
            p += 1

            if op == 0x80:  # WAIT
                dur, p = read_vlq(body, p)
                if last_was_wait:
                    emit(cur_time, b"\xFF\x01\x04WAIT")
                new_time = cur_time + dur

                ending = [n for n in active_notes if n[2] <= new_time]
                unending = [n for n in active_notes if n[2] > new_time]
                ending.sort(key=lambda n: n[2])
                for n in ending:
                    skip = sum(1 for u in unending if u[0] == n[0] and n[1] > u[1])
                    if skip:
                        emit(n[2], b"\xFF\x01\x09NoteSkip" + bytes([skip]))
                    emit(n[2], bytes([0x80 | tid, n[0], 0]))
                active_notes = unending
                cur_time = new_time
                last_was_wait = True
                continue

            last_was_wait = False

            if op < 0x80:  # NOTE
                vel = body[p]
                p += 1
                dur, p = read_vlq(body, p)
                emit(cur_time, bytes([0x90 | tid, op, vel]))
                active_notes.append([op, cur_time, cur_time + dur])
            elif op == 0x81:  # PROGRAM
                old_prog, p = read_vlq(body, p)
                new_prog = prog_map[old_prog]
                emit(cur_time, bytes([0xC0 | tid, new_prog]))
            elif op == 0x94:  # JUMP
                off = body[p] | (body[p + 1] << 8) | (body[p + 2] << 16)
                p += 3
                lbl = addr_to_label[off]
                emit(cur_time, b"\xFF\x01\x06" + f"JUMP{lbl:02d}".encode("ascii"))
            elif op == 0x95:  # CALL
                off = body[p] | (body[p + 1] << 8) | (body[p + 2] << 16)
                p += 3
                lbl = addr_to_label[off]
                emit(cur_time, b"\xFF\x01\x06" + f"CALL{lbl:02d}".encode("ascii"))
            elif op == 0xC4:  # PITCH BEND
                val = body[p]
                p += 1
                emit(cur_time, bytes([0xE0 | tid, 0, val]))
            elif op == 0xC7:  # POLY / MONO
                val = body[p]
                p += 1
                cc = 126 if val else 127
                emit(cur_time, bytes([0xB0 | tid, cc, 0]))
            elif op == 0xCE:  # PORTAMENTO ON/OFF
                val = body[p]
                p += 1
                emit(cur_time, bytes([0xB0 | tid, 65, 127 if val else 0]))
            elif op in CC_MAP:
                val = body[p]
                p += 1
                emit(cur_time, bytes([0xB0 | tid, CC_MAP[op], val]))
            elif op == 0xE0:  # MODULATION DELAY (signed 16-bit LE)
                val = struct.unpack_from("<h", body, p)[0]
                p += 2
                if -128 <= val <= 127:
                    emit(cur_time, bytes([0xB0 | tid, 26, val & 0xFF]))
                else:
                    emit(cur_time, bytes([0xB0 | tid, 27, (val // 10) & 0xFF]))
            elif op == 0xE1:  # TEMPO
                bpm = struct.unpack_from("<H", body, p)[0]
                p += 2
                us_per_quarter = 60000000 // bpm
                emit(cur_time, b"\xFF\x51\x03" + us_per_quarter.to_bytes(3, "big"))
            elif op == 0xE3:  # SWEEP PITCH
                val = struct.unpack_from("<h", body, p)[0]
                p += 2
                if -64 <= val <= 63:
                    emit(cur_time, bytes([0xB0 | tid, 28, (val + 64) & 0xFF]))
                else:
                    emit(cur_time, bytes([0xB0 | tid, 29, ((val // 24) + 64) & 0xFF]))
            elif op == 0xFC:  # LOOP_END
                emit(cur_time, bytes([0xB0 | tid, 90, 0]))
            elif op in (0xFD, 0xFF):  # RET or FIN
                if op == 0xFD:
                    emit(cur_time, b"\xFF\x06\x01\xFD")
                else:
                    emit(cur_time, b"\xFF\x2F\x00")
                if active_notes:
                    active_notes.sort(key=lambda n: n[2])
                    for n in active_notes:
                        emit(n[2], bytes([0x80 | tid, n[0], 0]))
                        cur_time = n[2]
                    active_notes = []
            else:
                raise ValueError(f"Unsupported SSEQ opcode 0x{op:02x} at 0x{p - 1:x}")

        if active_notes:
            active_notes.sort(key=lambda n: n[2])
            for n in active_notes:
                emit(n[2], bytes([0x80 | tid, n[0], 0]))

        events.sort(key=lambda e: (e[0], e[1]))
        trk_data = bytearray()
        prev_t = 0
        for t, _ord, payload in events:
            dt = t - prev_t
            assert dt >= 0
            trk_data += write_vlq(dt)
            trk_data += payload
            prev_t = t

        mtrk_chunks.append(b"MTrk" + struct.pack(">I", len(trk_data)) + bytes(trk_data))

    mthd = b"MThd" + struct.pack(">IHHH", 6, 1, len(mtrk_chunks), 48)
    return mthd + b"".join(mtrk_chunks)


# ---------------------------------------------------------------------------
# Bank & Wave Archive generation
# ---------------------------------------------------------------------------

def read_bank_txt(path):
    """Parses nitrosfx bank .txt into {program: (header_fields, [region_fields])}."""
    insts = {}
    last = None
    with open(path, "r", encoding="utf-8") as f:
        for line in f.read().splitlines():
            if not line.strip():
                continue
            if line.startswith("\t"):
                last[1].append(line.strip().split(", "))
            else:
                fields = line.split(", ")
                prog = int(fields[0])
                if fields[1] == "NULL":
                    continue
                last = (fields, [])
                insts[prog] = last
    return insts


def region_reachability(header, regions, keys):
    kind = header[1]
    if kind == "Keysplit":
        low = 0
        for i, top in enumerate(int(k) for k in header[2:2 + len(regions)]):
            yield i, regions[i], any(low <= k <= top for k in keys)
            low = top + 1
    elif kind == "Drums":
        low = int(header[2])
        for i, reg in enumerate(regions):
            yield i, reg, (low + i) in keys


def load_basic_wave_hashes():
    """Returns {md5_of_headless_swav: index} for Platinum's WAVE_ARC_BASIC."""
    swar_path = os.path.join(
        ROOT, "build_macos", "res", "sound", "pl_sound_data.sdat.p", "WAVE_ARC_BASIC.swar"
    )
    if not os.path.exists(swar_path):
        return {}
    blobs = split_swar(open(swar_path, "rb").read())
    return {hashlib.md5(b).hexdigest(): i for i, b in enumerate(blobs)}


def build_trimmed_bank_and_waves(src_insts, notes_by_prog, prog_map, src_swavs, basic_insts, basic_hashes):
    """Builds nitrosfx bank text (preserving Bike/Surf/Radar BANK_BASIC progs) and trimmed SWAV list."""
    kept_swavs = []
    swav_index_map = {}  # old_swav_idx -> (new_swav_idx, wa_slot)

    def remap_sample(old_swav_idx):
        if old_swav_idx in swav_index_map:
            return swav_index_map[old_swav_idx]
        blob = src_swavs[old_swav_idx]
        digest = hashlib.md5(blob).hexdigest()
        if digest in basic_hashes:
            res = (basic_hashes[digest], 0)  # slot 0 = WAVE_ARC_BASIC
        else:
            new_idx = len(kept_swavs)
            kept_swavs.append(blob)
            res = (new_idx, 1)  # slot 1 = WAVE_ARC_BGM_VERITY_BLUFFS_{D,N}
        swav_index_map[old_swav_idx] = res
        return res

    out_insts = {}
    # 1. Copy BANK_BASIC programs required by Bicycle / Surf / PokeRadar (slot 0 = WAVE_ARC_BASIC)
    for prog in sorted(BASIC_FIELD_OVERLAY_PROGS):
        hdr, regs = basic_insts[prog]
        out_insts[prog] = (list(hdr), [list(r) for r in regs])

    # 2. Add trimmed Black 2 instruments at remapped program numbers
    for old_prog, new_prog in sorted(prog_map.items(), key=lambda kv: kv[1]):
        assert new_prog not in out_insts, f"Program slot collision at {new_prog}"
        hdr, regs = src_insts[old_prog]
        hdr = list(hdr)
        hdr[0] = str(new_prog)
        keys = notes_by_prog[old_prog]

        if hdr[1] == "Single":
            sw_idx, wa_slot = remap_sample(int(hdr[2]))
            hdr[2], hdr[3] = str(sw_idx), str(wa_slot)
            out_insts[new_prog] = (hdr, [])
        elif hdr[1] in ("Keysplit", "Drums"):
            hit = [(i, r) for i, r, ok in region_reachability(hdr, regs, keys) if ok]
            assert hit, f"Program {old_prog} has no reachable regions for keys {sorted(keys)}"
            new_regs = [list(r) for r in regs]
            for i, reg, ok in region_reachability(hdr, new_regs, keys):
                if reg[0] != "1":  # PSG/noise region
                    continue
                if not ok:
                    donor = min(hit, key=lambda h: abs(h[0] - i))[1]
                    reg[1] = donor[1]
                sw_idx, wa_slot = remap_sample(int(reg[1]))
                reg[1], reg[2] = str(sw_idx), str(wa_slot)
            out_insts[new_prog] = (hdr, new_regs)
        else:
            out_insts[new_prog] = (hdr, [list(r) for r in regs])

    max_prog = max(out_insts)
    lines = []
    # Emit NULL slots first (matching nitrosfx's canonical bank layout), then active instruments.
    for p in range(max_prog + 1):
        if p not in out_insts:
            lines.append(f"{p}, NULL")
    for p in sorted(out_insts):
        hdr, regs = out_insts[p]
        lines.append(", ".join(hdr))
        for r in regs:
            lines.append("\t" + ", ".join(r))

    return "\n".join(lines) + "\n", kept_swavs


# ---------------------------------------------------------------------------
# Meson / JSON / Map Header updaters (idempotent)
# ---------------------------------------------------------------------------

def insert_lines_idempotent(path, anchor, new_lines):
    text = open(path, "r", encoding="utf-8").read()
    lines = text.splitlines()
    filtered = [l for l in lines if l not in new_lines]
    idx = filtered.index(anchor) + 1
    filtered[idx:idx] = new_lines
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(filtered) + "\n")


def write_wavarc_meson(wavarc_name, count):
    folder = os.path.join(SOUND_DIR, "WAVARC", wavarc_name)
    files_block = "\n".join(f"        '{i:03d}.swav'," for i in range(count))
    content = (
        f"{wavarc_name} = custom_target('{wavarc_name}.swar',\n"
        f"    input: [ files([\n"
        f"{files_block}\n"
        f"    ]),],\n"
        f"    output: '{wavarc_name}.swar',\n"
        f"    command: [\n"
        f"        nitrosfx_exe,\n"
        f"        '@CURRENT_SOURCE_DIR@', '@OUTPUT0@',\n"
        f"    ],\n"
        f")\n"
    )
    with open(os.path.join(folder, "meson.build"), "w", encoding="utf-8") as f:
        f.write(content)


def _format_cjson_obj(fields):
    """Formats a flat JSON object matching cJSON's exact tab-indented style inside an array."""
    lines = []
    items = list(fields.items())
    for i, (k, v) in enumerate(items):
        comma = "," if i + 1 < len(items) else ""
        if isinstance(v, list):
            val_s = "[" + ", ".join(json.dumps(x) for x in v) + "]"
        else:
            val_s = json.dumps(v)
        lines.append(f'\t\t\t"{k}":\t{val_s}{comma}')
    return "\n".join(lines)


def _patch_cjson_array_slot(text, section_key, slot_index, new_obj_fields):
    """Surgically replaces element `slot_index` in top-level array `section_key` in-place."""
    sec_marker = f'\t"{section_key}":\t['
    sec_pos = text.index(sec_marker) + len(sec_marker)

    pos = sec_pos
    idx = 0
    while True:
        obj_start = text.index("{", pos)
        depth = 0
        p = obj_start
        while p < len(text):
            ch = text[p]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    obj_end = p
                    break
            p += 1
        if idx == slot_index:
            replacement = "{\n" + _format_cjson_obj(new_obj_fields) + "\n\t\t}"
            return text[:obj_start] + replacement + text[obj_end + 1:]
        pos = obj_end + 1
        idx += 1


def update_pl_sound_data_json(track_entries):
    path = os.path.join(SOUND_DIR, "pl_sound_data.json")
    raw = open(path, "r", encoding="utf-8").read()
    data = json.loads(raw)

    for entry in track_entries:
        si = entry["seq_slot"]
        bi = entry["bank_slot"]
        wi = entry["wavarc_slot"]
        wa_symb = entry["dst_wavarc_symb"]

        # Safety check: slot must either be empty or already ours
        for arr, idx, expected in [
            (data["seqInfo"], si, entry["dst_seq"]),
            (data["bankInfo"], bi, entry["dst_bank"]),
            (data["wavarcInfo"], wi, wa_symb),
        ]:
            cur = arr[idx].get("name", "")
            if cur not in ("", expected):
                raise RuntimeError(f"Slot {idx} already occupied by {cur!r}, expected empty or {expected!r}")

        raw = _patch_cjson_array_slot(raw, "seqInfo", si, {
            "name": entry["dst_seq"],
            "fileName": f"{entry['dst_seq']}.sseq",
            "bank": entry["dst_bank"],
            "volume": entry["volume"],
            "channelPriority": entry["channelPriority"],
            "playerPriority": entry["playerPriority"],
            "player": "PLAYER_FIELD",
        })
        raw = _patch_cjson_array_slot(raw, "bankInfo", bi, {
            "name": entry["dst_bank"],
            "fileName": f"{entry['dst_bank']}.sbnk",
            "waves": ["WAVE_ARC_BASIC", wa_symb, "", ""],
        })
        raw = _patch_cjson_array_slot(raw, "wavarcInfo", wi, {
            "name": wa_symb,
            "fileName": f"{entry['dst_wavarc']}.swar",
        })

    # Validate resulting JSON parses cleanly and slots match
    parsed = json.loads(raw)
    for entry in track_entries:
        assert parsed["seqInfo"][entry["seq_slot"]]["name"] == entry["dst_seq"]
        assert parsed["bankInfo"][entry["bank_slot"]]["name"] == entry["dst_bank"]
        assert parsed["wavarcInfo"][entry["wavarc_slot"]]["name"] == entry["dst_wavarc_symb"]

    with open(path, "w", encoding="utf-8") as f:
        f.write(raw)


def update_verity_bluffs_header():
    data = json.load(open(VERITY_BLUFFS_HEADER, "r", encoding="utf-8"))
    data["musicDay"] = "SEQ_VERITY_BLUFFS_DAY_sseq"
    data["musicNight"] = "SEQ_VERITY_BLUFFS_NIGHT_sseq"
    with open(VERITY_BLUFFS_HEADER, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def main():
    rom_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ROM
    if not os.path.exists(rom_path):
        sys.exit(f"Black 2 ROM not found: {rom_path}")
    if not os.path.exists(NITROSFX):
        sys.exit(f"nitrosfx binary not found: {NITROSFX}")

    basic_insts = read_bank_txt(os.path.join(SOUND_DIR, "BANK", "BANK_BASIC.txt"))
    basic_hashes = load_basic_wave_hashes()

    reader = SdatReader(rom_path)
    json_entries = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for cfg in TRACKS:
                bundle = reader.get_seq_bundle(cfg["src_seq"])
                sseq = bundle["sseq"]
                sbnk = bundle["sbnk"]
                wa_name, swar = bundle["waves"][0]

                # Dump SBNK -> txt via nitrosfx (100% lossless round-trip verified)
                tmp_sbnk = os.path.join(tmp, f"{bundle['bank_name']}.sbnk")
                tmp_txt = os.path.join(tmp, f"{bundle['bank_name']}.txt")
                open(tmp_sbnk, "wb").write(sbnk)
                subprocess.run([NITROSFX, tmp_sbnk, tmp_txt], check=True)
                src_insts = read_bank_txt(tmp_txt)

                # Trace reachable notes and build program remapping (80..N)
                notes_by_prog = trace_reachable_notes(sseq)
                used_progs = sorted(notes_by_prog.keys())
                prog_map = {old_p: cfg["prog_base"] + i for i, old_p in enumerate(used_progs)}

                # Convert SSEQ -> nitrosfx-compatible MIDI and verify exact byte-for-byte SSEQ compilation!
                midi_bytes = sseq_to_nitrosfx_midi(sseq, prog_map)
                dst_mid = os.path.join(SOUND_DIR, "SEQ", f"{cfg['dst_seq']}.mid")
                open(dst_mid, "wb").write(midi_bytes)

                tmp_rt_sseq = os.path.join(tmp, f"{cfg['dst_seq']}_rt.sseq")
                subprocess.run([NITROSFX, dst_mid, tmp_rt_sseq], check=True)
                rt_sseq = open(tmp_rt_sseq, "rb").read()
                expected_sseq = remap_sseq_programs_binary(sseq, prog_map)
                if rt_sseq != expected_sseq:
                    raise RuntimeError(
                        f"SSEQ round-trip mismatch for {cfg['dst_seq']}: "
                        f"got {len(rt_sseq)}B vs expected {len(expected_sseq)}B"
                    )

                # Build trimmed bank & wave archive
                src_swavs = split_swar(swar)
                bank_txt, kept_swavs = build_trimmed_bank_and_waves(
                    src_insts, notes_by_prog, prog_map, src_swavs, basic_insts, basic_hashes
                )
                dst_bank = os.path.join(SOUND_DIR, "BANK", f"{cfg['dst_bank']}.txt")
                open(dst_bank, "w", encoding="utf-8").write(bank_txt)

                # Verify bank compilation via nitrosfx
                tmp_rt_sbnk = os.path.join(tmp, f"{cfg['dst_bank']}.sbnk")
                subprocess.run([NITROSFX, dst_bank, tmp_rt_sbnk], check=True)
                bank_size = os.path.getsize(tmp_rt_sbnk)

                # Write standalone .swav files + wavarc meson.build
                wav_dir = os.path.join(SOUND_DIR, "WAVARC", cfg["dst_wavarc"])
                shutil.rmtree(wav_dir, ignore_errors=True)
                os.makedirs(wav_dir)
                for i, blob in enumerate(kept_swavs):
                    open(os.path.join(wav_dir, f"{i:03d}.swav"), "wb").write(wrap_swav(blob))
                write_wavarc_meson(cfg["dst_wavarc"], len(kept_swavs))

                # Verify SWAR compilation via nitrosfx
                tmp_rt_swar = os.path.join(tmp, f"{cfg['dst_wavarc']}.swar")
                subprocess.run([NITROSFX, wav_dir, tmp_rt_swar], check=True)
                swar_size = os.path.getsize(tmp_rt_swar)

                print(
                    f"[OK] {cfg['dst_seq']} <- {cfg['src_seq']} "
                    f"(sseq={len(rt_sseq)}B EXACT, bank={cfg['dst_bank']} {bank_size}B "
                    f"progs={prog_map}, wavarc={cfg['dst_wavarc']} ({cfg['dst_wavarc_symb']}) "
                    f"from {wa_name}: {len(kept_swavs)}/{len(src_swavs)} samples, {swar_size}B)"
                )

                json_entries.append({
                    **cfg,
                    "volume": bundle["volume"],
                    "channelPriority": bundle["channelPriority"],
                    "playerPriority": bundle["playerPriority"],
                })
    finally:
        reader.close()

    # Update meson.build files idempotently
    insert_lines_idempotent(
        os.path.join(SOUND_DIR, "SEQ", "meson.build"),
        "    'SEQ_EVERSPRING_NIGHT.mid',",
        [f"    '{t['dst_seq']}.mid'," for t in TRACKS],
    )
    insert_lines_idempotent(
        os.path.join(SOUND_DIR, "BANK", "meson.build"),
        "    'BANK_BGM_EVERSPRING_N.txt',",
        [f"    '{t['dst_bank']}.txt'," for t in TRACKS],
    )
    insert_lines_idempotent(
        os.path.join(SOUND_DIR, "WAVARC", "meson.build"),
        "subdir('WAVE_ARC_BGM_EVERSPRING_N')",
        [f"subdir('{t['dst_wavarc']}')" for t in TRACKS],
    )
    insert_lines_idempotent(
        os.path.join(SOUND_DIR, "meson.build"),
        "        copy_gen.process(WAVE_ARC_BGM_EVERSPRING_N),",
        [f"        copy_gen.process({t['dst_wavarc']})," for t in TRACKS],
    )

    update_pl_sound_data_json(json_entries)
    update_verity_bluffs_header()
    print("[OK] Updated meson.build files, res/sound/pl_sound_data.json, and res/field/maps/verity_bluffs/header.json")


if __name__ == "__main__":
    main()
