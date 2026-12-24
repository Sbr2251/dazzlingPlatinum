#!/usr/bin/env python3
"""Host tests for the field data guards (no game build needed).

Compiles the real src/field_data_validate.c and src/map_matrix.c with a
stub NARC, then feeds them the forged assets the loaders have to stop on:
fractional and oversized prop sections, matrices past 900 cells, truncated
optional sections, zone events and init scripts at and past their buffers,
forged internal counts, LZ10 streams that overrun or crowd their in-place
margin, and BDHC arrays and indices past their buffer. Matrix 256 also has
to stay matrix 256 through the real loader, getter and both path reveals,
which is the case a byte-sized ID used to alias onto the main map.

With --build DIR it also runs the Python land validator and the event, init
and matrix shape rules over that build's archives, and prints what it finds.

Usage: python3 tools/dazzling/test/test_field_data_validate.py [--build DIR]
"""

import argparse
import glob
import importlib.util
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))

STUBS = {
    "nitro.h": r"""
#ifndef STUB_NITRO_H
#define STUB_NITRO_H
#include <stdint.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef int8_t s8; typedef int16_t s16; typedef int32_t s32; typedef int64_t s64;
typedef int BOOL; typedef int32_t fx32;
#define TRUE 1
#define FALSE 0
#define NELEMS(a) (sizeof(a) / sizeof(*(a)))
#define GF_ASSERT(expr) ((void)(expr))
static inline void MI_CpuCopy8(const void *src, void *dest, unsigned long size) { memcpy(dest, src, size); }
static inline void MI_CpuFill16(void *dest, int value, unsigned long size) {
    u16 *p = dest; for (unsigned long i = 0; i < size / 2; i++) p[i] = (u16)value;
}
#endif
""",
    "constants/heap.h": "#ifndef S_H\n#define S_H\nenum HeapID { HEAP_ID_FIELD1, HEAP_ID_FIELD2 };\n#endif\n",
    "heap.h": "#ifndef S_HEAP\n#define S_HEAP\n#include <stddef.h>\nvoid *Heap_Alloc(int heapID, size_t size);\nvoid Heap_Free(void *p);\n#endif\n",
    "map_header.h": "#ifndef S_MH\n#define S_MH\nint MapHeader_GetMapMatrixID(int mapHeaderID);\n#endif\n",
    "narc.h": r"""
#ifndef S_NARC
#define S_NARC
#include <nitro.h>
#include "constants/heap.h"
#include "constants/heap.h"
#define NARC_INDEX_FIELDDATA__MAPMATRIX__MAP_MATRIX 0
u32 NARC_GetMemberSizeByIndexPair(int narcID, int memberIndex);
void *NARC_AllocAtEndAndReadWholeMemberByIndexPair(int narcID, int memberIndex, enum HeapID heapID);
#endif
""",
}

HARNESS = r"""
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <nitro.h>
#include "constants/heap.h"
#include "constants/field/bdhc.h"
#include "constants/field/field_data.h"
#include "constants/field/map_matrix.h"
#include "field_data_validate.h"
#include "map_matrix.h"
#include "struct_defs/events.h"

static int failures;
static char error[FIELD_DATA_ERROR_SIZE];
static const u8 *members[512];
static u32 memberSizes[512];
static int nextMatrixID;
static jmp_buf contentErrorJump;
static char contentError[512];

void *Heap_Alloc(int heapID, size_t size) { (void)heapID; return calloc(1, size); }
void Heap_Free(void *p) { free(p); }
int MapHeader_GetMapMatrixID(int mapHeaderID) { (void)mapHeaderID; return nextMatrixID; }
u32 NARC_GetMemberSizeByIndexPair(int narcID, int memberIndex) { (void)narcID; return memberSizes[memberIndex]; }
void *NARC_AllocAtEndAndReadWholeMemberByIndexPair(int narcID, int memberIndex, enum HeapID heapID) {
    (void)narcID; (void)heapID;
    void *p = malloc(memberSizes[memberIndex]);
    memcpy(p, members[memberIndex], memberSizes[memberIndex]);
    return p;
}
void ErrorHandling_ContentError(const char *asset, int id, const char *problem) {
    snprintf(contentError, sizeof(contentError), "%s %d: %s", asset, id, problem);
    longjmp(contentErrorJump, 1);
}

static void check(const char *name, int got, int want) {
    if (got != want) { printf("FAIL %s: got %d, want %d (%s)\n", name, got, want, error); failures++; }
    error[0] = 0;
}
static void put16(u8 *p, u32 v) { p[0] = v; p[1] = v >> 8; }
static void put32(u8 *p, u32 v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }

/* A matrix member with the requested shape, filled with a known pattern. */
static u32 makeMatrix(u8 *buf, int w, int h, int headers, int altitudes, int prefix) {
    int cells = w * h, o = 0;
    buf[o++] = w; buf[o++] = h; buf[o++] = headers; buf[o++] = altitudes; buf[o++] = prefix;
    for (int i = 0; i < prefix; i++) buf[o++] = 'm';
    if (headers) for (int i = 0; i < cells; i++) { put16(buf + o, 1000 + i); o += 2; }
    if (altitudes) for (int i = 0; i < cells; i++) buf[o++] = 7;
    for (int i = 0; i < cells; i++) { put16(buf + o, 500 + i); o += 2; }
    return o;
}
static BOOL validMatrix(u8 *buf, u32 size) {
    FieldDataMatrix m;
    return FieldData_ValidateMatrix(buf, size, MAP_MATRIX_MAX_WIDTH, MAP_MATRIX_MAX_HEIGHT,
                                    MAP_MATRIX_MAX_SIZE, MAP_MATRIX_MAX_NAME_LENGTH, &m, error, sizeof(error));
}

int main(void) {
    static u8 buf[300000];
    u32 n;

    n = makeMatrix(buf, 30, 30, 1, 1, 3);
    check("matrix_900_cells", validMatrix(buf, n), 1);
    check("matrix_placeholder_1x1", validMatrix(buf, makeMatrix(buf, 1, 1, 0, 0, 6)), 1);
    check("matrix_901_cells", validMatrix(buf, makeMatrix(buf, 17, 53, 0, 0, 0)), 0);
    check("matrix_31_wide", validMatrix(buf, makeMatrix(buf, 31, 29, 0, 0, 0)), 0);
    check("matrix_31_tall", validMatrix(buf, makeMatrix(buf, 29, 31, 0, 0, 0)), 0);
    check("matrix_prefix_16", validMatrix(buf, makeMatrix(buf, 2, 2, 0, 0, 16)), 1);
    check("matrix_prefix_17", validMatrix(buf, makeMatrix(buf, 2, 2, 0, 0, 17)), 0);
    n = makeMatrix(buf, 3, 3, 1, 1, 2);
    check("matrix_truncated_optional", validMatrix(buf, n - 4), 0);
    check("matrix_trailing", validMatrix(buf, n + 1), 0);
    buf[2] = 2; check("matrix_bad_flag", validMatrix(buf, n), 0);
    check("matrix_short_header", validMatrix(buf, 4), 0);
    check("matrix_empty_grid", validMatrix(buf, makeMatrix(buf, 0, 3, 0, 0, 0)), 0);

    /* The real loader, getter and reveals, for matrix 0 and matrix 256. */
    static u8 mainBuf[8192], frontierBuf[256];
    u32 mainSize = makeMatrix(mainBuf, 30, 30, 1, 1, 3);
    u32 frontierSize = makeMatrix(frontierBuf, 3, 3, 0, 0, 10);
    members[0] = mainBuf; memberSizes[0] = mainSize;
    members[256] = frontierBuf; memberSizes[256] = frontierSize;
    MapMatrix *matrix = MapMatrix_New();
    nextMatrixID = 256;
    MapMatrix_Load(42, matrix);
    check("matrix_256_id", MapMatrix_GetMatrixID(matrix), 256);
    check("matrix_256_width", MapMatrix_GetWidth(matrix), 3);
    MapMatrix before = *matrix;
    MapMatrix_RevealSpringPath(matrix);
    MapMatrix_RevealSeabreakPath(matrix);
    check("matrix_256_reveals_untouched", memcmp(&before, matrix, sizeof(before)) == 0, 1);

    nextMatrixID = 0;
    MapMatrix_Load(3, matrix);
    check("matrix_0_id", MapMatrix_GetMatrixID(matrix), 0);
    MapMatrix_RevealSpringPath(matrix);
    MapMatrix_RevealSeabreakPath(matrix);
    check("matrix_0_spring", matrix->data.landDataIDs[23 + 30 * 21] == 176 && matrix->data.altitudes[24 + 30 * 22] == 2, 1);
    check("matrix_0_seabreak", matrix->data.landDataIDs[30 * 15 + 28] == 119 && matrix->data.landDataIDs[30 * 17 + 27] == 122, 1);
    MainMapMatrixData *main = MainMapMatrixData_Load(HEAP_ID_FIELD2);
    check("main_reader", MainMapMatrixData_GetMapHeaderIDAtCoords(main, 29, 29), 1000 + 899);

    /* A shrunken matrix 0 stops both the town map reader and a reveal. */
    members[0] = frontierBuf; memberSizes[0] = frontierSize;
    if (setjmp(contentErrorJump) == 0) { MainMapMatrixData_Load(HEAP_ID_FIELD2); check("main_shrunken", 0, 1); }
    else check("main_shrunken", strstr(contentError, "main matrix") != NULL, 1);
    nextMatrixID = 0; MapMatrix_Load(3, matrix);
    if (setjmp(contentErrorJump) == 0) { MapMatrix_RevealSpringPath(matrix); check("reveal_outside", 0, 1); }
    else check("reveal_outside", strstr(contentError, "reveal cell") != NULL, 1);
    members[0] = mainBuf; memberSizes[0] = mainSize;

    u32 count = 999;
    check("props_128", FieldData_ValidatePropSection(128 * 48, 48, 128, &count, error, sizeof(error)) && count == 128, 1);
    check("props_129", FieldData_ValidatePropSection(129 * 48, 48, 128, &count, error, sizeof(error)), 0);
    check("props_fractional", FieldData_ValidatePropSection(146, 48, 128, &count, error, sizeof(error)), 0);
    check("props_negative", FieldData_ValidatePropSection(-48, 48, 128, &count, error, sizeof(error)), 0);
    check("props_none", FieldData_ValidatePropSection(0, 48, 128, &count, error, sizeof(error)) && count == 0, 1);

    /* Zone events, at the buffer exactly and forged in each section. */
    u32 strides[4] = { sizeof(BgEvent), sizeof(ObjectEvent), sizeof(WarpEvent), sizeof(CoordEvent) };
    u32 counts[4], offsets[4];
    memset(buf, 0, 8192);
    put32(buf, 152); put32(buf + 4 + 152 * 20, 0); put32(buf + 8 + 152 * 20, 0); put32(buf + 12 + 152 * 20, 1);
    check("events_exact_3072", FieldData_ValidateZoneEvents(buf, 3072, ZONE_EVENTS_BUFFER_SIZE, strides, counts, offsets, error, sizeof(error)), 1);
    check("events_offsets", counts[0] == 152 && counts[3] == 1 && offsets[3] == 3056, 1);
    check("events_3073", FieldData_ValidateZoneEvents(buf, 3073, ZONE_EVENTS_BUFFER_SIZE, strides, counts, offsets, error, sizeof(error)), 0);
    for (int section = 0; section < 4; section++) {
        memset(buf, 0, 256);
        put32(buf + section * 4, 0xFFFFFFFFu);
        char name[64]; snprintf(name, sizeof(name), "events_forged_count_%d", section);
        check(name, FieldData_ValidateZoneEvents(buf, 64, ZONE_EVENTS_BUFFER_SIZE, strides, counts, offsets, error, sizeof(error)), 0);
    }
    memset(buf, 0, 256);
    check("events_empty_map", FieldData_ValidateZoneEvents(buf, 16, ZONE_EVENTS_BUFFER_SIZE, strides, counts, offsets, error, sizeof(error)), 1);
    check("events_short_count", FieldData_ValidateZoneEvents(buf, 14, ZONE_EVENTS_BUFFER_SIZE, strides, counts, offsets, error, sizeof(error)), 0);
    check("events_trailing", FieldData_ValidateZoneEvents(buf, 20, ZONE_EVENTS_BUFFER_SIZE, strides, counts, offsets, error, sizeof(error)), 0);

    /* Init scripts: a frame table that fills the buffer exactly, then the
       terminators and offsets the per-frame reader depends on. */
    memset(buf, 0, 1024);
    buf[0] = 1; put32(buf + 1, 1); buf[5] = 0;
    for (int i = 0; i < 41; i++) put16(buf + 6 + i * 6, 0x4000 + i);
    check("init_exact_256", FieldData_ValidateInitScripts(buf, 256, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 1);
    check("init_257", FieldData_ValidateInitScripts(buf, 257, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    put16(buf + 6 + 41 * 6, 0x4000);
    check("init_frame_no_terminator", FieldData_ValidateInitScripts(buf, 256, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    memset(buf, 0, 1024); buf[0] = 2;
    check("init_entry_no_terminator", FieldData_ValidateInitScripts(buf, 5, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    check("init_terminator", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 1);
    buf[0] = 9; check("init_bad_type", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    buf[0] = 1; put32(buf + 1, 500);
    check("init_frame_outside", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    put32(buf + 1, (u32)-100);
    check("init_frame_before", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    check("init_empty", FieldData_ValidateInitScripts(buf, 0, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);

    FieldDataLandSections s = { 2048, 144, 4096, 16 };
    u32 member = 16 + 2048 + 144 + 4096 + 16;
    check("land_ok", FieldData_ValidateLandHeader(member, 16, &s, 2048, 48, 128, 0x40000, 16, error, sizeof(error)), 1);
    check("land_sum", FieldData_ValidateLandHeader(member + 1, 16, &s, 2048, 48, 128, 0x40000, 16, error, sizeof(error)), 0);
    s.terrainAttributesSize = 2044;
    check("land_terrain", FieldData_ValidateLandHeader(member - 4, 16, &s, 2048, 48, 128, 0x40000, 16, error, sizeof(error)), 0);
    s.terrainAttributesSize = 2048; s.mapModelSize = 3;
    check("land_model_3", FieldData_ValidateLandHeader(member - 4093, 16, &s, 2048, 48, 128, 0x40000, 16, error, sizeof(error)), 0);
    s.mapModelSize = 0x40001;
    check("land_model_past_buffer", FieldData_ValidateLandHeader(16 + 2048 + 144 + 0x40001 + 16, 16, &s, 2048, 48, 128, 0x40000, 16, error, sizeof(error)), 0);
    s.mapModelSize = 4096; s.bdhcSize = -1;
    check("land_negative", FieldData_ValidateLandHeader(member, 16, &s, 2048, 48, 128, 0x40000, 16, error, sizeof(error)), 0);

    /* Models. The LZ10 stream is eight literals, then a back-reference to
       all of them, which needs a real in-place margin. */
    BOOL compressed; u32 output;
    memset(buf, 0, 1024); memcpy(buf, "BMD0", 4);
    check("model_plain_exact", FieldData_ValidateMapModelHeader(buf, 0x40000, 0x40000, &compressed, &output, error, sizeof(error)) && !compressed, 1);
    check("model_plain_over", FieldData_ValidateMapModelHeader(buf, 0x40001, 0x40000, &compressed, &output, error, sizeof(error)), 0);
    buf[0] = 'X';
    check("model_unknown", FieldData_ValidateMapModelHeader(buf, 64, 0x40000, &compressed, &output, error, sizeof(error)), 0);
    memset(buf, 0, 1024);
    put32(buf, 0x10 | (16 << 8));
    buf[4] = 0; memcpy(buf + 5, "BMD0test", 8);
    buf[13] = 0x80; buf[14] = 5 << 4; buf[15] = 7; /* copy 8 from 8 back */
    check("lz10_ok", FieldData_ValidateLZ10(buf, 16, 0x40000, error, sizeof(error)), 1);
    /* A long copy followed by literals crowds the margin in the middle,
       even though the final output fits the buffer exactly. */
    put32(buf, 0x10 | (32 << 8)); buf[14] = 13 << 4; buf[16] = 0; memcpy(buf + 17, "12345678", 8);
    check("lz10_no_margin", FieldData_ValidateLZ10(buf, 25, 32, error, sizeof(error)), 0);
    check("lz10_margin_one_more", FieldData_ValidateLZ10(buf, 25, 33, error, sizeof(error)), 1);
    put32(buf, 0x10 | (16 << 8)); buf[14] = 5 << 4; buf[16] = 0;
    check("lz10_truncated", FieldData_ValidateLZ10(buf, 12, 0x40000, error, sizeof(error)), 0);
    buf[15] = 20;
    check("lz10_backref_before", FieldData_ValidateLZ10(buf, 16, 0x40000, error, sizeof(error)), 0);
    buf[15] = 7; buf[14] = 6 << 4;
    check("lz10_output_overrun", FieldData_ValidateLZ10(buf, 16, 0x40000, error, sizeof(error)), 0);
    buf[14] = 5 << 4; buf[16] = 1;
    check("lz10_nonzero_padding", FieldData_ValidateLZ10(buf, 17, 0x40000, error, sizeof(error)), 0);
    put32(buf, 0x10 | (0x40001 << 8));
    check("lz10_output_past_buffer", FieldData_ValidateLZ10(buf, 16, 0x40000, error, sizeof(error)), 0);

    /* BDHC at 64 KiB exactly, then forged counts and indices. */
    FieldDataBDHC bdhc;
    memset(buf, 0, 70000); memcpy(buf, "BDHC", 4); put16(buf + 4, 8192);
    check("bdhc_exact_64k", FieldData_ValidateBDHCHeader(buf, 16 + 65536, BDHC_BUFFER_SIZE, &bdhc, error, sizeof(error)), 1);
    put16(buf + 4, 8193);
    check("bdhc_past_64k", FieldData_ValidateBDHCHeader(buf, 16 + 65544, BDHC_BUFFER_SIZE, &bdhc, error, sizeof(error)), 0);
    put16(buf + 4, 8192);
    check("bdhc_count_mismatch", FieldData_ValidateBDHCHeader(buf, 16 + 65528, BDHC_BUFFER_SIZE, &bdhc, error, sizeof(error)), 0);
    buf[0] = 'X';
    check("bdhc_magic", FieldData_ValidateBDHCHeader(buf, 16 + 65536, BDHC_BUFFER_SIZE, &bdhc, error, sizeof(error)), 0);

    memset(buf, 0, 1024); memcpy(buf, "BDHC", 4);
    u32 cs[6] = { 2, 1, 1, 1, 1, 1 };
    for (int i = 0; i < 6; i++) put16(buf + 4 + i * 2, cs[i]);
    u32 section = 16 + 16 + 12 + 4 + 8 + 8 + 2;
    check("bdhc_small_header", FieldData_ValidateBDHCHeader(buf, section, BDHC_BUFFER_SIZE, &bdhc, error, sizeof(error)), 1);
    u8 *expanded = buf + 16;
    put16(expanded + 32, 0); put16(expanded + 34, 1); /* plate points */
    put16(expanded + 40 + 4, 1);                     /* strip reads one entry */
    check("bdhc_indices_ok", FieldData_ValidateBDHCIndices(expanded, &bdhc, error, sizeof(error)), 1);
    put16(expanded + 34, 2);
    check("bdhc_plate_index", FieldData_ValidateBDHCIndices(expanded, &bdhc, error, sizeof(error)), 0);
    put16(expanded + 34, 1); put16(expanded + 40 + 6, 1);
    check("bdhc_strip_index", FieldData_ValidateBDHCIndices(expanded, &bdhc, error, sizeof(error)), 0);
    put16(expanded + 40 + 6, 0); put16(expanded + 48, 1);
    check("bdhc_access_index", FieldData_ValidateBDHCIndices(expanded, &bdhc, error, sizeof(error)), 0);

    if (failures) { printf("%d field data check(s) failed\n", failures); return 1; }
    printf("All field data checks passed.\n");
    return 0;
}
"""


def narc_members(path):
    data = open(path, "rb").read()
    fat = struct.unpack_from("<H", data, 12)[0]
    fat_size, count = struct.unpack_from("<IH", data, fat + 4)
    btn = fat + fat_size
    fimg = btn + struct.unpack_from("<I", data, btn + 4)[0]
    out = []
    for i in range(count):
        start, end = struct.unpack_from("<II", data, fat + 12 + i * 8)
        out.append(data[fimg + 8 + start:fimg + 8 + end])
    return out


def audit_build(build):
    """Run the checks over every map in a build and list what they find."""
    spec = importlib.util.spec_from_file_location(
        "compress_land_data", os.path.join(ROOT, "tools/scripts/compress_land_data.py"))
    land_tools = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(land_tools)
    problems = []

    matrices = narc_members(os.path.join(build, "fielddata/mapmatrix/map_matrix.narc"))
    for i, d in enumerate(matrices):
        if len(d) < 5:
            problems.append(f"map_matrix {i}: {len(d)} bytes"); continue
        w, h, headers, altitudes, prefix = d[:5]
        cells = w * h
        expected = 5 + prefix + (cells * 2 if headers else 0) + (cells if altitudes else 0) + cells * 2
        if (not w or not h or w > 30 or h > 30 or cells > 900 or prefix > 16
                or headers > 1 or altitudes > 1 or expected != len(d)):
            problems.append(f"map_matrix {i}: {w}x{h} headers={headers} altitudes={altitudes} "
                            f"prefix={prefix} member={len(d)} sections={expected}")
        if i == 0 and (w, h, bool(headers)) != (30, 30, True):
            problems.append("map_matrix 0: the town map can't copy this grid whole")

    strides = (20, 32, 12, 16)
    events = narc_members(os.path.join(build, "fielddata/eventdata/zone_event.narc"))
    for i, d in enumerate(events):
        offset, counts = 0, []
        try:
            for stride in strides:
                count = struct.unpack_from("<I", d, offset)[0]
                counts.append(count); offset += 4 + count * stride
            if offset != len(d) or len(d) > 3072:
                problems.append(f"zone_event {i}: {len(d)} bytes, counts {counts} end at {offset}")
        except struct.error:
            problems.append(f"zone_event {i}: {len(d)} bytes ends inside a count")

    names = {}
    naix = os.path.join(build, "res/field/maps/scr_seq.naix")
    for name, index in re.findall(r"#define (\S+) (\d+)", open(naix).read()):
        names[int(index)] = name
    scripts = narc_members(os.path.join(build, "fielddata/script/scr_seq.narc"))
    inits = [(i, names[i], scripts[i]) for i in names
             if names[i].startswith("scripts_init_") and names[i] != "scripts_init_new_game"]
    for i, name, d in inits:
        if len(d) > 256:
            problems.append(f"{name} ({i}): {len(d)} bytes"); continue
        offset = 0
        while offset < len(d) and d[offset]:
            if d[offset] not in (1, 2, 3, 4) or len(d) - offset < 5:
                problems.append(f"{name} ({i}): bad entry at {offset}"); break
            if d[offset] == 1:
                table = offset + 5 + struct.unpack_from("<i", d, offset + 1)[0]
                while 0 <= table and len(d) - table >= 2 and struct.unpack_from("<H", d, table)[0]:
                    table += 6
                if not 0 <= table or len(d) - table < 2:
                    problems.append(f"{name} ({i}): frame table has no terminator")
            offset += 5
        if offset >= len(d):
            problems.append(f"{name} ({i}): no entry terminator")

    land = narc_members(os.path.join(build, "fielddata/land_data/land_data.narc"))
    peak = {"props": 0, "model": 0, "bdhc": 0}
    for i, d in enumerate(land):
        try:
            sizes = land_tools.validate_land_data(d)
            peak["props"] = max(peak["props"], sizes[1] // 48)
            model = d[16 + sizes[0] + sizes[1]:16 + sizes[0] + sizes[1] + sizes[2]]
            peak["model"] = max(peak["model"], sizes[2] if model[:4] == b"BMD0"
                                else struct.unpack_from("<I", model)[0] >> 8)
            peak["bdhc"] = max(peak["bdhc"], sizes[3] - 16)
        except ValueError as e:
            problems.append(f"land_data {i}: {e}")

    print(f"audited {len(matrices)} matrices, {len(events)} zone event sets "
          f"(largest {max(map(len, events))} bytes), {len(inits)} init script sets "
          f"(largest {max(len(d) for _, _, d in inits)} bytes) and {len(land)} land files "
          f"(peak {peak['props']} props, {peak['model']}-byte model, {peak['bdhc']}-byte BDHC)")
    for problem in problems:
        print(f"FINDING {problem}")
    print(f"{len(problems)} finding(s) in {build}")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", help="also audit every map in this build's archives")
    args = parser.parse_args()
    compiler = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not compiler:
        print("SKIP: no host C compiler found")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        stubs = os.path.join(tmp, "stubs")
        for rel, text in STUBS.items():
            path = os.path.join(stubs, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "w").write(text)
        src = os.path.join(tmp, "harness.c")
        open(src, "w").write(HARNESS)
        exe = os.path.join(tmp, "test_field_data_validate")
        subprocess.run([compiler, "-std=c99", "-Wall", "-Wextra", "-Werror", "-Wno-ignored-qualifiers", "-Wno-unused-parameter", "-include", "nitro.h", "-DSDK_PORT",
                        "-I", stubs, "-I", os.path.join(ROOT, "include"), src,
                        os.path.join(ROOT, "src/field_data_validate.c"),
                        os.path.join(ROOT, "src/map_matrix.c"), "-o", exe], check=True)
        result = subprocess.run([exe]).returncode
    if args.build:
        audit_build(args.build)
    return result


if __name__ == "__main__":
    sys.exit(main())
