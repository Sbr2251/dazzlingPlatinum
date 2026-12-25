#!/usr/bin/env python3
"""Compress the map model section of a land data (map_data_*.bin) file.

A land data file is a 16-byte header of four little-endian u32 section sizes
(terrain attributes, map props, map model, BDHC) followed by the sections in
that order. This tool replaces the map model section (an NSBMD, magic "BMD0")
with an LZ10 stream as read by MI_UncompressLZ8, and rewrites the model size in
the header to the on-disk (compressed, 4-byte padded) size. All other sections
are copied unchanged, so sequential readers that skip the model section by its
header size keep working.

The game decompresses the model in place inside its fixed-size model buffer:
the compressed stream is read into the tail of the buffer and decompressed to
the start of it (see LandData_BeginMapModelRead in src/overlay005/land_data.c).
That is only safe if the decompressor's writes never overtake its reads, so
this tool simulates the decompression and keeps the model uncompressed when the
buffer would be too small, or when compression would not save space. The game
tells the two apart by the "BMD0" magic.

Usage: compress_land_data.py INPUT OUTPUT [--buffer-size N]
"""

from __future__ import annotations

import argparse
import struct
import sys

LAND_DATA_HEADER_SIZE = 16
MAP_MODEL_SECTION = 2
MAP_MODEL_MAGIC = b"BMD0"

# Must match MAP_MODEL_FILE_SIZE in include/overlay005/loaded_map_buffers.h.
DEFAULT_MAP_MODEL_BUFFER_SIZE = 0x60000

TERRAIN_ATTRIBUTES_SIZE = 0x800
MAP_PROP_FILE_SIZE = 48
MAX_LOADED_MAP_PROPS = 128
BDHC_HEADER_SIZE = 16
BDHC_BUFFER_SIZE = 0x10000
BDHC_STRIDES = (8, 12, 4, 8, 8, 2)
BDHC_NAMES = ("points", "normals", "constants", "plates", "strips", "access list entries")

LZ10_MIN_MATCH = 3
LZ10_MAX_MATCH = 18
LZ10_WINDOW = 4096
LZ10_MAX_CHAIN = 256


def lz10_compress(data: bytes) -> bytes:
    """Greedy LZ10 encoder with one-step lazy matching, 4-byte padded."""
    n = len(data)
    if n >= 1 << 24:
        raise ValueError("LZ10 input too large")

    heads = {}

    def insert(p):
        if p + LZ10_MIN_MATCH <= n:
            heads.setdefault(data[p:p + LZ10_MIN_MATCH], []).append(p)

    def find(p):
        if p + LZ10_MIN_MATCH > n:
            return 0, 0
        chain = heads.get(data[p:p + LZ10_MIN_MATCH])
        if not chain:
            return 0, 0
        limit = min(LZ10_MAX_MATCH, n - p)
        best_len = 0
        best_disp = 0
        for k in range(len(chain) - 1, max(-1, len(chain) - 1 - LZ10_MAX_CHAIN), -1):
            cand = chain[k]
            disp = p - cand
            if disp > LZ10_WINDOW:
                break
            length = LZ10_MIN_MATCH
            while length < limit and data[cand + length] == data[p + length]:
                length += 1
            if length > best_len:
                best_len = length
                best_disp = disp
                if length == limit:
                    break
        return best_len, best_disp

    tokens = []
    pos = 0
    inserted = 0
    while pos < n:
        while inserted < pos:
            insert(inserted)
            inserted += 1
        length, disp = find(pos)
        if length >= LZ10_MIN_MATCH and length < LZ10_MAX_MATCH and pos + 1 < n:
            insert(pos)
            inserted = pos + 1
            next_length, _ = find(pos + 1)
            if next_length > length:
                tokens.append((0, data[pos]))
                pos += 1
                continue
        if length >= LZ10_MIN_MATCH:
            tokens.append((length, disp))
            pos += length
        else:
            tokens.append((0, data[pos]))
            pos += 1

    out = bytearray((0x10 | (n << 8)).to_bytes(4, "little"))
    for i in range(0, len(tokens), 8):
        flag_index = len(out)
        out.append(0)
        flags = 0
        for bit, (length, value) in enumerate(tokens[i:i + 8]):
            if length:
                flags |= 0x80 >> bit
                d = value - 1
                out.append(((length - LZ10_MIN_MATCH) << 4) | (d >> 8))
                out.append(d & 0xFF)
            else:
                out.append(value)
        out[flag_index] = flags

    while len(out) % 4:
        out.append(0)

    return bytes(out)


def lz10_decompress_in_place_margin(src: bytes) -> tuple[bytes, int]:
    """Decompress src the way MI_UncompressLZ8 does and return the output plus
    the minimum offset the stream must start at, relative to the output start,
    for an overlapping in-place decompression to be safe.

    MI_UncompressLZ8 reads a whole token before writing any of its bytes, so a
    token that ends at input offset r and writes output bytes [o, o + len) is
    safe iff o + len <= start + r, i.e. start >= o + len - r.
    """
    header = int.from_bytes(src[0:4], "little")
    if header & 0xFF != 0x10:
        raise ValueError("not LZ10")

    size = header >> 8
    out = bytearray()
    i = 4
    margin = 0

    while len(out) < size:
        flags = src[i]
        i += 1

        for bit in range(8):
            if len(out) >= size:
                break

            if flags & (0x80 >> bit):
                b0, b1 = src[i], src[i + 1]
                i += 2
                length = (b0 >> 4) + LZ10_MIN_MATCH
                disp = (((b0 & 0xF) << 8) | b1) + 1
                if disp > len(out):
                    raise ValueError("LZ10 back-reference before start of output")
                for _ in range(length):
                    out.append(out[-disp])
            else:
                out.append(src[i])
                i += 1

            margin = max(margin, len(out) - i)

    if len(out) != size:
        raise ValueError("LZ10 stream overran its declared size")

    return bytes(out), margin


def validate_lz10(src: bytes, buffer_size: int) -> int:
    """Walk an LZ10 stream the way MI_UncompressLZ8 does, without trusting it.

    Returns the output size. The source span, every back-reference, the
    exact output length and the in-place margin all have to hold, because
    the runtime decompressor checks none of them itself.
    """
    if len(src) < 4 or src[0] != 0x10:
        raise ValueError("map model is neither BMD0 nor LZ10")
    size = int.from_bytes(src[0:4], "little") >> 8
    if not 4 <= size <= buffer_size:
        raise ValueError(f"LZ10 map model expands to {size} bytes, outside 4..{buffer_size}")
    if len(src) > buffer_size:
        raise ValueError(f"map model section is {len(src)} bytes, past the {buffer_size}-byte model buffer")

    source = 4
    output = 0
    margin = 0
    while output < size:
        if source >= len(src):
            raise ValueError(f"LZ10 stream ends after {output} of {size} output bytes")
        flags = src[source]
        source += 1
        for bit in range(8):
            if output >= size:
                break
            if flags & (0x80 >> bit):
                if len(src) - source < 2:
                    raise ValueError(f"LZ10 back-reference at {source} is cut short")
                length = (src[source] >> 4) + LZ10_MIN_MATCH
                displacement = (((src[source] & 0xF) << 8) | src[source + 1]) + 1
                source += 2
                if displacement > output:
                    raise ValueError(f"LZ10 back-reference reaches {displacement} bytes back after only {output} output bytes")
                if length > size - output:
                    raise ValueError(f"LZ10 back-reference writes past the {size}-byte output")
                output += length
            else:
                if source >= len(src):
                    raise ValueError(f"LZ10 stream ends after {output} of {size} output bytes")
                source += 1
                output += 1
            margin = max(margin, output - source)

    if len(src) - source >= 4 or any(src[source:]):
        raise ValueError("LZ10 stream leaves more than zero alignment padding unread")
    if buffer_size - len(src) < margin:
        raise ValueError(f"LZ10 model needs a {margin}-byte in-place margin, but the buffer leaves {buffer_size - len(src)}")
    return size


def validate_nsbmd(model: bytes) -> None:
    """The container check in FieldData_ValidateNsbmd, against the real span.

    Texture binding follows headerSize and the first block offset on sight,
    so magic alone was never enough. The C loader repeats the container and
    section checks. This build-time half also walks the scene command
    stream, which means shipped models don't need that walk repeated while
    the game runs.
    """
    def span(offset, length):
        return 0 <= offset <= len(model) and length <= len(model) - offset
    def u16(at): return struct.unpack_from("<H", model, at)[0]
    def u32(at): return struct.unpack_from("<I", model, at)[0]
    if len(model) < 16 or model[:4] != MAP_MODEL_MAGIC:
        raise ValueError(f"map model is {len(model)} bytes, too small for an NSBMD container")
    if u16(4) != 0xFEFF or u16(6) != 2:
        raise ValueError("map model byte order or version is not the NSBMD the binder reads")
    if u32(8) != len(model):
        raise ValueError(f"map model declares {u32(8)} bytes, but its span holds {len(model)}")
    header, blocks = u16(12), u16(14)
    if header < 16 or not blocks or not span(header, blocks * 4):
        raise ValueError("map model block table is outside its span")
    model_set = None
    for i in range(blocks):
        block = u32(header + i * 4)
        if not span(block, 8) or u32(block + 4) < 8 or not span(block, u32(block + 4)):
            raise ValueError(f"map model block {i} is outside its span")
        if i == 0:
            model_set = block
            if model[block:block + 4] != b"MDL0":
                raise ValueError("map model's first block is not MDL0")
    block_size, dict_at = u32(model_set + 4), model_set + 8
    if block_size < 16 or not span(dict_at, 8):
        raise ValueError("map model MDL0 has no whole dictionary")
    entries, dict_size = model[dict_at + 1], u16(dict_at + 2)
    entry = dict_at + u16(dict_at + 6)
    if entries != 1 or not span(dict_at, dict_size) or dict_at + dict_size > model_set + block_size or not span(entry, 4):
        raise ValueError("map model dictionary does not hold one whole entry")
    unit, name = u16(entry), entry + u16(entry + 2)
    if unit < 4 or not span(entry + 4, unit) or not span(name, 16) or entry + 4 + unit > dict_at + dict_size or name + 16 > dict_at + dict_size:
        raise ValueError("map model dictionary entry or name is outside its dictionary")
    at = model_set + u32(entry + 4)
    if not span(at, 16) or u32(at) < 16 or not span(at, u32(at)) or at + u32(at) > model_set + block_size:
        raise ValueError("map model itself is outside its MDL0 block")
    x = model[at:at + u32(at)]
    def x16(a): return struct.unpack_from("<H", x, a)[0]
    def x32(a): return struct.unpack_from("<I", x, a)[0]
    def dictionary(a, end):
        if a + 8 > end: raise ValueError("inner dictionary is outside its section")
        n, ds, e = x[a + 1], x16(a + 2), a + x16(a + 6)
        if a + ds > end or e + 4 > len(x): raise ValueError("inner dictionary is outside its section")
        unit, name = x16(e), e + x16(e + 2)
        if unit < 4 or e + 4 + unit * n > a + ds or name + 16 * n > a + ds:
            raise ValueError("inner dictionary entries are outside it")
        return [x[e + 4 + i * unit:e + 4 + (i + 1) * unit] for i in range(n)]
    if len(x) < 64:
        raise ValueError("inner map model is too small for its fixed header")
    sbc, mat, shp, evp = x32(4), x32(8), x32(12), x32(16)
    if not (64 <= sbc < mat < shp <= evp <= len(x)) or not all(x[23:26]):
        raise ValueError("inner map model sections are outside its declared size")
    nodes = dictionary(64, sbc)
    if len(nodes) != x[23] or any(64 + struct.unpack_from("<I", d)[0] + 4 > sbc for d in nodes):
        raise ValueError("inner node data is outside its section")
    mats = dictionary(mat + 4, shp)
    if len(mats) != x[24]:
        raise ValueError("inner material count doesn't match")
    for d in mats:
        a = mat + struct.unpack_from("<I", d)[0]
        if a + 40 > shp or x16(a + 2) < 40 or a + x16(a + 2) > shp:
            raise ValueError("inner material data is outside its section")
    for off in (x16(mat), x16(mat + 2)):
        for d in dictionary(mat + off, shp):
            lst, n = mat + struct.unpack_from("<H", d)[0], d[2]
            if lst + n > shp or any(v >= x[24] for v in x[lst:lst + n]):
                raise ValueError("inner material list is outside its section")
    shapes = dictionary(shp, evp)
    if len(shapes) != x[25]:
        raise ValueError("inner shape count doesn't match")
    for d in shapes:
        a = shp + struct.unpack_from("<I", d)[0]
        if a + 16 > evp or a + x32(a + 8) + x32(a + 12) > evp:
            raise ValueError("inner shape data is outside its section")

    # Walk the stream with the lengths in NNS_G3dFuncSbcTable. That table
    # defines commands 0..13 and leaves the rest null, while its handlers
    # read operands without checking the section end. Optional matrix
    # operands appear only for the exact flag values those handlers test,
    # so this doesn't narrow the transforms the interpreter accepts.
    #
    # The walk also tracks state the handlers read without establishing.
    # ENVMAP and PRJMAP dereference the current material result, which only
    # MAT creates, and SHP would draw with the previous model's material
    # registers. Restoring a matrix slot this stream hasn't stored leaks
    # geometry state in the same way, while Maya and SI3D joint scaling can
    # read a parent's entry from a global scale cache.
    #
    # Nothing else needs an ordering rule. A draw starts visible, so NODE
    # doesn't have to come first, and there's no current-shape state for a
    # later command to read. MAT and NODEMIX compute their material and
    # envelope cache misses, NODEDESC creates and clears its joint result
    # inside the handler, and the caller flushes the current base matrix
    # that BB, BBY and POSSCALE transform.
    if x[21] > 2:
        raise ValueError(f"inner map model scaling rule {x[21]} has no joint-scale handler")
    cursor = sbc
    material_set = False
    stored_matrices = set()
    scale_cached = {0}  # G3dDrawInternal_ marks node 0's scale as one
    while True:
        if cursor >= mat:
            raise ValueError("inner scene commands reach the material section without RET")
        command, option = x[cursor] & 0x1F, x[cursor] & 0xE0
        if command > 13:
            raise ValueError(f"inner scene command {command} at {cursor} has no interpreter handler")
        length = {0: 1, 1: 1, 2: 3, 3: 2, 4: 2, 5: 2,
                  10: 9, 11: 1, 12: 3, 13: 3}.get(command)
        if command in (6, 7, 8):  # NODEDESC, BB, BBY
            length = (4 if command == 6 else 2) + (option in (0x40, 0x60)) + (option in (0x20, 0x60))
        elif command == 9:  # NODEMIX needs its count before its length exists
            if cursor + 3 > mat:
                raise ValueError(f"inner scene command 9 at {cursor} runs past its section")
            if x[cursor + 2] < 2:
                raise ValueError(f"inner NODEMIX at {cursor} mixes {x[cursor + 2]} nodes, not at least 2")
            length = 3 + x[cursor + 2] * 3
        if cursor + length > mat:
            raise ValueError(f"inner scene command {command} at {cursor} runs past its section")

        def reference(kind, index, count):
            if index >= count:
                raise ValueError(f"inner scene command at {cursor} names {kind} {index} of {count}")
        def matrix(index):
            if index >= 31:
                raise ValueError(f"inner scene command at {cursor} names matrix slot {index} of 31")
        def restore(index):
            matrix(index)
            if index not in stored_matrices:
                raise ValueError(f"inner scene command at {cursor} restores matrix slot {index}, which this stream hasn't stored")
        def require_material(name):
            if not material_set:
                raise ValueError(f"inner {name} at {cursor} comes before any MAT command")
        def optional_matrices(base):
            # The handlers restore the source before they store the
            # destination, even though the destination byte comes first.
            if option in (0x40, 0x60):
                restore(x[cursor + base] if option == 0x40 else x[cursor + base + 1])
            if option in (0x20, 0x60):
                matrix(x[cursor + base])
                stored_matrices.add(x[cursor + base])

        if command == 2:  # NODE
            reference("node", x[cursor + 1], x[23])
        elif command == 3:  # MTX
            restore(x[cursor + 1])
        elif command == 4:  # MAT
            reference("material", x[cursor + 1], x[24])
            material_set = True
        elif command in (12, 13):  # ENVMAP, PRJMAP
            reference("material", x[cursor + 1], x[24])
            require_material("ENVMAP" if command == 12 else "PRJMAP")
        elif command == 5:  # SHP
            reference("shape", x[cursor + 1], x[25])
            require_material("SHP")
        elif command == 6:
            reference("node", x[cursor + 1], x[23])
            reference("node", x[cursor + 2], x[23])  # parent, read by joint scaling
            if x[21] == 1:  # Maya writes its own cache before applying a parent's
                if x[cursor + 3] & 2:
                    scale_cached.add(x[cursor + 1])
                if x[cursor + 3] & 1 and x[cursor + 2] not in scale_cached:
                    raise ValueError(f"inner NODEDESC at {cursor} applies node {x[cursor + 2]}'s scale before it's cached")
            elif x[21] == 2:  # SI3D always reads the parent, then caches this node
                if x[cursor + 2] not in scale_cached:
                    raise ValueError(f"inner NODEDESC at {cursor} reads node {x[cursor + 2]}'s scale before it's cached")
                scale_cached.add(x[cursor + 1])
            optional_matrices(4)
        elif command in (7, 8):
            reference("node", x[cursor + 1], x[23])
            optional_matrices(2)
        elif command == 9:
            matrix(x[cursor + 1])
            for entry in range(cursor + 3, cursor + length, 3):
                restore(x[entry])
                reference("node", x[entry + 1], x[23])
                if evp + (x[entry + 1] + 1) * 84 > len(x):
                    raise ValueError(f"inner NODEMIX at {cursor} has no envelope matrix for node {x[entry + 1]}")
            stored_matrices.add(x[cursor + 1])
        elif command == 10:  # CALLDL sends bytes relative to this command
            offset, size = struct.unpack_from("<II", x, cursor + 1)
            if size < 4 or offset > len(x) - cursor or size > len(x) - cursor - offset:
                raise ValueError(f"inner CALLDL at {cursor} sends {size} bytes from {offset}, outside the model")
        cursor += length
        if command == 1:  # RET, apart from zero alignment to the next section
            if mat - cursor >= 4 or any(x[cursor:mat]):
                raise ValueError("inner scene commands leave more than zero alignment padding after RET")
            break


def validate_land_data(data: bytes, buffer_size: int = DEFAULT_MAP_MODEL_BUFFER_SIZE) -> list[int]:
    """Check a whole land member against every destination the field uses.

    The runtime repeats the section checks on the archive it actually
    loads. This half fails the build next to the authored file instead,
    and it's also where the scene command stream gets its full walk.
    Returns the four section sizes.
    """
    if len(data) < LAND_DATA_HEADER_SIZE:
        raise ValueError("land data file is too small")

    sizes = list(struct.unpack_from("<4i", data, 0))
    terrain, props, model_size, bdhc_size = sizes
    if any(size < 0 for size in sizes):
        raise ValueError(f"land section sizes are {sizes}, and one is negative")
    if LAND_DATA_HEADER_SIZE + sum(sizes) != len(data):
        raise ValueError(f"section sizes {sizes} do not add up to the file size {len(data)}")
    if terrain != TERRAIN_ATTRIBUTES_SIZE:
        raise ValueError(f"terrain attributes are {terrain} bytes, not {TERRAIN_ATTRIBUTES_SIZE}")
    if props % MAP_PROP_FILE_SIZE:
        raise ValueError(f"prop section is {props} bytes, not a whole number of {MAP_PROP_FILE_SIZE}-byte records")
    if props // MAP_PROP_FILE_SIZE > MAX_LOADED_MAP_PROPS:
        raise ValueError(f"prop section has {props // MAP_PROP_FILE_SIZE} records, past the {MAX_LOADED_MAP_PROPS} the field holds")
    if model_size < 4:
        raise ValueError(f"map model is {model_size} bytes, too small to say what it is")
    if model_size > buffer_size:
        raise ValueError(f"map model is {model_size:#x} bytes, larger than the {buffer_size:#x}-byte model buffer")
    if bdhc_size < BDHC_HEADER_SIZE:
        raise ValueError(f"BDHC section is {bdhc_size} bytes, too small for its header")

    model_start = LAND_DATA_HEADER_SIZE + terrain + props
    model = data[model_start:model_start + model_size]
    if model[:4] != MAP_MODEL_MAGIC:
        validate_lz10(model, buffer_size)
        # The expanded output meets the container check too; a stream that
        # expands to four magic bytes is as cut-short as a plain one.
        validate_nsbmd(lz10_decompress_in_place_margin(model)[0])
    else:
        validate_nsbmd(model)

    bdhc = data[model_start + model_size:]
    if bdhc[:4] != b"BDHC":
        raise ValueError("BDHC section does not start with BDHC")
    counts = struct.unpack_from("<6H", bdhc, 4)
    expanded = sum(count * stride for count, stride in zip(counts, BDHC_STRIDES))
    if expanded > BDHC_BUFFER_SIZE:
        raise ValueError(f"BDHC arrays expand to {expanded} bytes, past the {BDHC_BUFFER_SIZE}-byte buffer")
    if BDHC_HEADER_SIZE + expanded != bdhc_size:
        raise ValueError(f"BDHC counts {counts} need {BDHC_HEADER_SIZE + expanded} bytes, but the section is {bdhc_size}")

    offsets = []
    offset = BDHC_HEADER_SIZE
    for count, stride in zip(counts, BDHC_STRIDES):
        offsets.append(offset)
        offset += count * stride
    for i in range(counts[3]):
        plate = struct.unpack_from("<4H", bdhc, offsets[3] + i * 8)
        for index, target in zip(plate, (0, 0, 1, 2)):
            if index >= counts[target]:
                raise ValueError(f"BDHC plate {i} points at {BDHC_NAMES[target]} {index} of {counts[target]}")
    for i in range(counts[4]):
        _scanline, count, start = struct.unpack_from("<iHH", bdhc, offsets[4] + i * 8)
        if start > counts[5] or count > counts[5] - start:
            raise ValueError(f"BDHC strip {i} reads access entries {start}..{start + count} of {counts[5]}")
    for i in range(counts[5]):
        plate = struct.unpack_from("<H", bdhc, offsets[5] + i * 2)[0]
        if plate >= counts[3]:
            raise ValueError(f"BDHC access entry {i} points at plate {plate} of {counts[3]}")
    return sizes


def compress_land_data(data: bytes, buffer_size: int) -> tuple[bytes, bool]:
    sizes = validate_land_data(data, buffer_size)

    model_start = LAND_DATA_HEADER_SIZE + sizes[0] + sizes[1]
    model_end = model_start + sizes[MAP_MODEL_SECTION]
    model = data[model_start:model_end]

    if model[:4] != MAP_MODEL_MAGIC:
        raise ValueError(f"map model section does not start with {MAP_MODEL_MAGIC!r}")

    compressed = lz10_compress(model)
    decompressed, margin = lz10_decompress_in_place_margin(compressed)
    if decompressed != model:
        raise AssertionError("LZ10 round trip mismatch")

    # The game reads the compressed stream so that it ends at the end of the
    # model buffer, then decompresses it to the start of the buffer.
    stream_start = buffer_size - len(compressed)
    if len(compressed) >= len(model) or stream_start < margin:
        return data, False

    sizes[MAP_MODEL_SECTION] = len(compressed)
    out = struct.pack("<4I", *sizes) + data[LAND_DATA_HEADER_SIZE:model_start] + compressed + data[model_end:]

    return out, True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--buffer-size", type=lambda s: int(s, 0), default=DEFAULT_MAP_MODEL_BUFFER_SIZE)
    args = parser.parse_args()

    with open(args.input, "rb") as f:
        data = f.read()

    try:
        out, _ = compress_land_data(data, args.buffer_size)
    except (ValueError, AssertionError) as e:
        print(f"{args.input}: {e}", file=sys.stderr)
        return 1

    with open(args.output, "wb") as f:
        f.write(out)

    return 0


if __name__ == "__main__":
    sys.exit(main())
