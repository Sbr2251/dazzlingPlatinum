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
and matrix shape rules over that build's archives. Any finding fails the
test, and a packed land member with oversized terrain attributes proves the
audit doesn't just print its findings and pass anyway.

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
u16 NARC_GetMemberCountByIndexPair(int narcID);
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
static int memberCount = 512;
static int allocFails;
static jmp_buf contentErrorJump;
static char contentError[512];

void *Heap_Alloc(int heapID, size_t size) { (void)heapID; return calloc(1, size); }
void Heap_Free(void *p) { free(p); }
int MapHeader_GetMapMatrixID(int mapHeaderID) { (void)mapHeaderID; return nextMatrixID; }
u32 NARC_GetMemberSizeByIndexPair(int narcID, int memberIndex) { (void)narcID; return memberSizes[memberIndex]; }
u16 NARC_GetMemberCountByIndexPair(int narcID) { (void)narcID; return memberCount; }
void *NARC_AllocAtEndAndReadWholeMemberByIndexPair(int narcID, int memberIndex, enum HeapID heapID) {
    (void)narcID; (void)heapID;
    if (allocFails) return NULL;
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

int main(int argc, char **argv) {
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

    memberCount = 300; nextMatrixID = 300;
    if (setjmp(contentErrorJump) == 0) { MapMatrix_Load(3, matrix); check("matrix_missing", 0, 1); }
    else check("matrix_missing", strstr(contentError, "does not hold") != NULL, 1);
    memberCount = 512; memberSizes[300] = 4522; members[300] = mainBuf; nextMatrixID = 300;
    if (setjmp(contentErrorJump) == 0) { MapMatrix_Load(3, matrix); check("matrix_oversized_before_alloc", 0, 1); }
    else check("matrix_oversized_before_alloc", strstr(contentError, "larger than") != NULL, 1);
    allocFails = 1; nextMatrixID = 256;
    if (setjmp(contentErrorJump) == 0) { MapMatrix_Load(3, matrix); check("matrix_alloc_failure", 0, 1); }
    else check("matrix_alloc_failure", strstr(contentError, "could not hold") != NULL, 1);
    allocFails = 0;

    { u16 ids[226], distinct[16]; u8 indices[226];
      for (int i = 0; i < 225; i++) ids[i] = i % 16;
      check("underground_225_16", FieldData_ValidateSeparateTerrain(ids, 225, 16, 225, 16, distinct, indices, error, sizeof(error)), 1);
      ids[224] = 16;
      check("underground_17th", FieldData_ValidateSeparateTerrain(ids, 225, 16, 225, 16, distinct, indices, error, sizeof(error)), 0);
      check("separate_226_cells", FieldData_ValidateSeparateTerrain(ids, 226, 16, 225, 16, distinct, indices, error, sizeof(error)), 0);
      for (int i = 0; i < 9; i++) ids[i] = 7;
      check("one_block_mode", FieldData_ValidateSeparateTerrain(ids, 9, 1, 225, 16, distinct, indices, error, sizeof(error)), 1);
      check("fewer_than_expected", FieldData_ValidateSeparateTerrain(ids, 9, 16, 225, 16, distinct, indices, error, sizeof(error)), 0);
    }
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
    for (int i = 0; i < 41; i++) put16(buf + 6 + i * 6, 0x4001 + i);
    check("init_exact_256", FieldData_ValidateInitScripts(buf, 256, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 1);
    check("init_257", FieldData_ValidateInitScripts(buf, 257, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    put16(buf + 6 + 41 * 6, 0x4001);
    check("init_frame_no_terminator", FieldData_ValidateInitScripts(buf, 256, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    memset(buf, 0, 1024); buf[0] = 2;
    check("init_entry_no_terminator", FieldData_ValidateInitScripts(buf, 5, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    check("init_terminator", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 1);
    buf[0] = 9; check("init_bad_type", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    buf[0] = 1; put32(buf + 1, 500);
    check("init_frame_outside", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    put32(buf + 1, (u32)-100);
    check("init_frame_before", FieldData_ValidateInitScripts(buf, 6, INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0);
    { static const u8 backward[] = { 2,0,0,0,0, 1,0xf7,0xff,0xff,0xff, 0,0 };
      check("init_frame_backward_inside", FieldData_ValidateInitScripts(backward, sizeof(backward), INIT_SCRIPTS_BUFFER_SIZE, error, sizeof(error)), 0); }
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

    { /* A whole small NSBMD, then each offset the binder follows. */
      static u8 model[128];
      memset(model, 0, sizeof(model)); memcpy(model, "BMD0", 4);
      put16(model + 4, 0xFEFF); put16(model + 6, 2); put32(model + 8, 84); put16(model + 12, 16); put16(model + 14, 1); put32(model + 16, 20);
      memcpy(model + 20, "MDL0", 4); put32(model + 24, 64);
      model[29] = 1; put16(model + 30, 40); put16(model + 34, 8);
      put16(model + 36, 4); put16(model + 38, 8); put32(model + 40, 48);
      put32(model + 68, 16);
      check("nsbmd_inner_16_bytes", FieldData_ValidateNsbmd(model, 84, error, sizeof(error)), 0);
      check("nsbmd_magic_only", FieldData_ValidateNsbmd(model, 4, error, sizeof(error)), 0);
      check("nsbmd_cut_short", FieldData_ValidateNsbmd(model, 83, error, sizeof(error)), 0);
      put32(model + 16, 0xFFFFFFF0u); check("nsbmd_block_offset", FieldData_ValidateNsbmd(model, 84, error, sizeof(error)), 0); put32(model + 16, 20);
      put32(model + 40, 1000); check("nsbmd_model_location", FieldData_ValidateNsbmd(model, 84, error, sizeof(error)), 0); put32(model + 40, 48);
      put32(model + 68, 17); check("nsbmd_model_extent", FieldData_ValidateNsbmd(model, 84, error, sizeof(error)), 0);
    }
    if (argc > 2) {
        for (int k = 1; k <= 2; k++) {
            FILE *f = fopen(argv[k], "rb"); fseek(f, 0, SEEK_END); long n2 = ftell(f); fseek(f, 0, SEEK_SET);
            u8 *d = malloc(n2); if (fread(d, 1, n2, f) != (size_t)n2) return 2; fclose(f);
            check(k == 1 ? "nsbmd_real_model" : "nsbmd_inner_16_bytes_file", FieldData_ValidateNsbmd(d, n2, error, sizeof(error)), k == 1);
            free(d);
        }
    }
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


def narc_member_spans(data):
    """Each member's (start, end) in the archive file itself."""
    fat = struct.unpack_from("<H", data, 12)[0]
    fat_size, count = struct.unpack_from("<IH", data, fat + 4)
    btn = fat + fat_size
    fimg = btn + struct.unpack_from("<I", data, btn + 4)[0]
    spans = []
    for i in range(count):
        start, end = struct.unpack_from("<II", data, fat + 12 + i * 8)
        spans.append((fimg + 8 + start, fimg + 8 + end))
    return spans


def narc_members(path):
    data = open(path, "rb").read()
    return [data[start:end] for start, end in narc_member_spans(data)]


# Everything audit_build reads, so the negative case can copy just these.
AUDIT_FILES = ("fielddata/mapmatrix/map_matrix.narc", "fielddata/eventdata/zone_event.narc",
               "res/field/maps/scr_seq.naix", "fielddata/script/scr_seq.narc",
               "fielddata/land_data/land_data.narc")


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
                table_offset = struct.unpack_from("<I", d, offset + 1)[0]
                table = offset + 5 + table_offset
                while table_offset and table < len(d) and d[table]:
                    if len(d) - table < 6:
                        table = len(d); break
                    table += 6
                if table_offset and table >= len(d):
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


def audit_rejects_oversized_land(build):
    """The same audit over a copy whose packed land member outgrew its header.

    Terrain attributes are a fixed 2048 bytes, so claiming 4095 makes the
    section sizes stop adding up to the member. The authored files can't
    produce this case, because the packer validates them on the way in,
    which is exactly why the packed archive needs checking on its own.
    """
    with tempfile.TemporaryDirectory(prefix="field-audit-") as tmp:
        for rel in AUDIT_FILES:
            path = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.copyfile(os.path.join(build, rel), path)
        path = os.path.join(tmp, "fielddata/land_data/land_data.narc")
        data = bytearray(open(path, "rb").read())
        spans = narc_member_spans(data)
        member = min(14, len(spans) - 1)
        struct.pack_into("<i", data, spans[member][0], 4095)
        open(path, "wb").write(data)
        problems = audit_build(tmp)
    return member, [p for p in problems if p.startswith(f"land_data {member}:")]


def land_model(path):
    """The plain NSBMD in an authored land file, or None when it isn't one."""
    land = open(path, "rb").read()
    if len(land) < 16:
        return None
    ta, props, model_size, _bdhc = struct.unpack_from("<4i", land)
    model = land[16 + ta + props:16 + ta + props + model_size]
    return model if model[:4] == b"BMD0" else None


def scene_stream(model):
    """(inner offset, [(offset, byte, length)]) for a model's scene commands.

    Offsets are relative to the inner model. The lengths are the scene
    interpreter's, which is what lets this test find a specimen stream in
    whatever maps are checked in today rather than pinning byte offsets
    inside one named map that its author can move tomorrow.
    """
    def u16(at): return struct.unpack_from("<H", model, at)[0]
    def u32(at): return struct.unpack_from("<I", model, at)[0]
    block = u32(u16(12))
    dictionary = block + 8
    entry = dictionary + u16(dictionary + 6)
    inner = block + u32(entry + 4)
    cursor, end = u32(inner + 4), u32(inner + 8)
    commands = []
    while cursor < end:
        byte = model[inner + cursor]
        command, option = byte & 0x1F, byte & 0xE0
        length = {0: 1, 1: 1, 2: 3, 3: 2, 4: 2, 5: 2, 10: 9, 11: 1, 12: 3, 13: 3}.get(command)
        if command in (6, 7, 8):
            length = (4 if command == 6 else 2) + (option in (0x40, 0x60)) + (option in (0x20, 0x60))
        elif command == 9:
            length = 3 + model[inner + cursor + 2] * 3
        if length is None or cursor + length > end:
            return inner, []
        commands.append((cursor, byte, length))
        cursor += length
        if command == 1:
            break
    return inner, commands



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
        sources = sorted(glob.glob(os.path.join(ROOT, "res/field/mapmodels/data/map_data_*.bin")))
        specimens = []
        for source in sources:
            model = land_model(source)
            if model is not None:
                inner, commands = scene_stream(model)
                if commands:
                    specimens.append((source, model, inner, commands))
        # A simple stream: NODEDESC storing matrix 0, NODE, POSSCALE, MAT,
        # SHP, one more two-byte command, and a RET with alignment padding.
        def simple(specimen):
            _source, model, inner, commands = specimen
            if len(commands) < 7 or commands[-1][1] & 0x1F != 1:
                return False
            sbc = commands[0][0]
            opening = model[inner + sbc:inner + sbc + 12]
            return (opening[:9] == bytes((38, 0, 0, 0, 0, 2, 0, 1, 11))
                    and opening[9] == 4 and opening[11] == 5
                    and commands[5][2] == 2
                    and commands[-1][0] + 1 < struct.unpack_from("<I", model, inner + 8)[0])
        source, real, inner, commands = next(x for x in specimens if simple(x))
        sbc, ret = commands[0][0], commands[-1][0]
        print(f"scene-stream specimen: {os.path.basename(source)}, commands {sbc}..{ret}")
        block = struct.unpack_from("<I", real, struct.unpack_from("<H", real, 12)[0])[0]
        cut = bytearray(real[:inner + 16])
        struct.pack_into("<I", cut, 8, len(cut))
        struct.pack_into("<I", cut, block + 4, len(cut) - block)
        struct.pack_into("<I", cut, inner, 16)
        real_path, cut_path = os.path.join(tmp, "real.bmd"), os.path.join(tmp, "cut.bmd")
        open(real_path, "wb").write(real); open(cut_path, "wb").write(cut)
        spec = importlib.util.spec_from_file_location("compress_land_data", os.path.join(ROOT, "tools/scripts/compress_land_data.py"))
        tools = importlib.util.module_from_spec(spec); spec.loader.exec_module(tools)
        tools.validate_nsbmd(real)
        try:
            tools.validate_nsbmd(bytes(cut)); print("FAIL packer accepted inner 16 bytes"); return 1
        except ValueError:
            pass
        # The specimen stream, with the three bad endings and references
        # from review.
        bad_streams = {}
        bad = bytearray(real); bad[inner + ret:inner + ret + 2] = bytes((0, 5)); bad_streams["SHP operand in materials"] = bad
        bad = bytearray(real); bad[inner + sbc + 12] = 255; bad_streams["first SHP names shape 255"] = bad
        bad = bytearray(real); bad[inner + ret] = 0; bad_streams["RET removed"] = bad
        # Commands that read state an earlier command has to establish.
        # Changing just the NODE byte is the ENVMAP/PRJMAP crash.
        for name, at, replacement in (
            ("ENVMAP before MAT", sbc + 5, (12,)),
            ("PRJMAP before MAT", sbc + 5, (13,)),
            ("SHP before MAT", sbc + 9, (5,)),
            ("MTX restores an unstored slot", sbc + 5, (3, 1, 0)),
            ("NODEDESC restores an unstored slot", sbc, (0x46,)),
            ("BB restores an unstored slot", sbc + 5, (0x47,)),
            ("BBY restores an unstored slot", sbc + 5, (0x48,)),
            ("NODEMIX restores an unstored slot", sbc + 5, (9, 2, 2, 1, 0, 128, 0, 0, 128)),
            ("scaling rule has no handler", 21, (3,)),
        ):
            bad = bytearray(real); bad[inner + at:inner + at + len(replacement)] = bytes(replacement)
            bad_streams[name] = bad
        # The same ENVMAP and PRJMAP are fine once MAT has run: each takes
        # the first shape's place, with a NOP keeping the stream aligned.
        for command in (12, 13):
            good = bytearray(real); good[inner + sbc + 11:inner + sbc + 15] = bytes((command, 0, 0, 0))
            tools.validate_nsbmd(bytes(good))
        print("ok   packer accepts ENVMAP and PRJMAP after MAT")
        # The parent-scale rules need at least three nodes, with the second
        # NODEDESC describing node 1 under node 0. Pointing it at node 2
        # makes Maya (when applying) and SI3D read a cold cache.
        def multi_node(specimen):
            _source, model, inner, commands = specimen
            described = [at for at, byte, _n in commands if byte & 0x1F == 6]
            return (model[inner + 23] >= 3 and len(described) >= 2
                    and model[inner + described[1] + 1:inner + described[1] + 3] == bytes((1, 0)))
        source, other, other_inner, other_commands = next(x for x in specimens if multi_node(x))
        described = [at for at, byte, _n in other_commands if byte & 0x1F == 6][1]
        print(f"parent-scale specimen: {os.path.basename(source)}, {other[other_inner + 23]} nodes")
        for name, rule, flags in (("Maya parent scale isn't cached", 1, 1),
                                  ("SI3D parent scale isn't cached", 2, 0)):
            bad = bytearray(other); bad[other_inner + 21] = rule
            bad[other_inner + described + 2:other_inner + described + 4] = bytes((2, flags)); bad_streams[name] = bad
        for name, bad in bad_streams.items():
            try:
                tools.validate_nsbmd(bytes(bad)); print(f"FAIL packer accepted {name}"); return 1
            except ValueError as e:
                print(f"ok   packer rejects {name}: {e}")
        for source in sources:
            tools.validate_land_data(open(source, "rb").read())
        print(f"ok   scene streams and land sections in all {len(sources)} authored files")
        result = subprocess.run([exe, real_path, cut_path]).returncode
    spec = importlib.util.spec_from_file_location(
        "compress_land_data", os.path.join(ROOT, "tools/scripts/compress_land_data.py"))
    land_tools = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(land_tools)
    for model in (b"BMD0", b"BMD0" + bytes(80)):
        try:
            land_tools.validate_nsbmd(model)
            print("FAIL packer accepted a cut-short model"); return 1
        except ValueError:
            pass
    # A stream expanding to four magic bytes has to fail in the packer too.
    stream = struct.pack("<I", 0x10 | (4 << 8)) + bytes(1) + b"BMD0" + bytes(3)
    d = bytearray(16 + 2048 + len(stream) + 16)
    struct.pack_into("<4i", d, 0, 2048, 0, len(stream), 16)
    d[16 + 2048:16 + 2048 + len(stream)] = stream
    d[-16:-12] = b"BDHC"
    try:
        land_tools.validate_land_data(bytes(d))
        print("FAIL packer accepted LZ10 magic only"); return 1
    except ValueError:
        pass
    if args.build:
        if audit_build(args.build):
            return 1
        member, findings = audit_rejects_oversized_land(args.build)
        if not findings:
            print(f"FAIL build audit accepted packed land_data {member} with 4095 terrain bytes")
            return 1
        print(f"ok   build audit rejects oversized packed land_data {member}: {findings[0]}")
    return result


if __name__ == "__main__":
    sys.exit(main())
