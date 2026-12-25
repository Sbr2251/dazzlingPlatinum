#include "terrain_bounds.h"

#include <math.h>
#include <string.h>

// NNS G3D model layout (NNSG3dResMdl and friends in res_struct.h). The
// parser reads bytes rather than casting structures, because it runs on
// assets it has not trusted yet and every offset needs its bound first.
#define MODEL_INFO_OFFSET 0x14
#define MODEL_NODE_INFO_OFFSET 0x40

static u32 Read16(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8);
}

static u32 Read32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static BOOL Span(u32 size, u64 offset, u64 length)
{
    return offset <= size && length <= size - offset;
}

static s32 SignExtend(u32 value, int bits)
{
    u32 mask = (1u << bits) - 1;
    value &= mask;
    return (value & (1u << (bits - 1))) ? (s32)value - (s32)(1u << bits) : (s32)value;
}

// One dictionary: entry count plus the offset each entry carries. Node and
// shape entries are both a single u32 offset from the dictionary's block.
static BOOL DictOffsets(const u8 *model, u32 size, u32 dict, u32 *count, u32 offsets[], u32 maxCount)
{
    if (!Span(size, dict, 8)) {
        return FALSE;
    }
    *count = model[dict + 1];
    if (*count == 0 || *count > maxCount) {
        return FALSE;
    }
    u64 entry64 = (u64)dict + Read16(model + dict + 6);
    if (!Span(size, entry64, 4)) {
        return FALSE;
    }
    u32 entry = (u32)entry64;
    u32 unit = Read16(model + entry);
    if (unit < 4 || !Span(size, (u64)entry + 4, (u64)unit * *count)) {
        return FALSE;
    }
    for (u32 i = 0; i < *count; i++) {
        offsets[i] = Read32(model + entry + 4 + unit * i);
    }
    return TRUE;
}

static void Include(double lo[3], double hi[3], const double point[3], BOOL *started)
{
    for (int i = 0; i < 3; i++) {
        if (!*started || point[i] < lo[i]) {
            lo[i] = point[i];
        }
        if (!*started || point[i] > hi[i]) {
            hi[i] = point[i];
        }
    }
    *started = TRUE;
}

// The remaster stands a pitched card upright about its lowest edge before
// it casts. Its full test also looks at material, texture and UVs, none of
// which can make more triangles qualify, so geometry alone is the safe
// over-approximation here.
static void IncludeCardProxy(TerrainBounds *out, double tri[3][3], BOOL *casterStarted)
{
    double yMin = tri[0][1], yMax = tri[0][1];
    for (int i = 1; i < 3; i++) {
        yMin = tri[i][1] < yMin ? tri[i][1] : yMin;
        yMax = tri[i][1] > yMax ? tri[i][1] : yMax;
    }
    if (yMax - yMin < 28.0) {
        return;
    }
    double a[3], b[3], n[3];
    for (int i = 0; i < 3; i++) {
        a[i] = tri[1][i] - tri[0][i];
        b[i] = tri[2][i] - tri[0][i];
    }
    n[0] = a[1] * b[2] - a[2] * b[1];
    n[1] = a[2] * b[0] - a[0] * b[2];
    n[2] = a[0] * b[1] - a[1] * b[0];
    double length = sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
    if (length == 0.0) {
        return;
    }
    for (int i = 0; i < 3; i++) {
        n[i] /= length;
    }
    double flat = n[0] * n[0] + n[2] * n[2];
    BOOL levelEdge = FALSE;
    for (int i = 0; i < 3; i++) {
        double dx = tri[(i + 1) % 3][0] - tri[i][0];
        double dy = tri[(i + 1) % 3][1] - tri[i][1];
        double dz = tri[(i + 1) % 3][2] - tri[i][2];
        levelEdge = levelEdge || (fabs(dy) <= 1.0 && dx * dx + dz * dz >= 256.0);
    }
    if (!(fabs(n[1]) > 0.18 && fabs(n[1]) < 0.78 && flat > 0.01 && levelEdge)) {
        return;
    }
    out->cardTriangles++;
    double gradient[3] = { n[0] * (-n[1] / flat), 0.0, n[2] * (-n[1] / flat) };
    double rise = sqrt(1.0 + gradient[0] * gradient[0] + gradient[2] * gradient[2]);
    for (int i = 0; i < 3; i++) {
        double dy = tri[i][1] - yMin;
        double upright[3] = { tri[i][0] - gradient[0] * dy, yMin + dy * rise, tri[i][2] - gradient[2] * dy };
        Include(out->casterLo, out->casterHi, upright, casterStarted);
    }
}

typedef struct Primitive {
    int type; // -1 outside a primitive, else the GX primitive type
    u32 count;
    double recent[4][3]; // the last four vertices, oldest first once full
} Primitive;

static void PrimitiveTriangle(TerrainBounds *out, Primitive *prim, int a, int b, int c, BOOL *casterStarted)
{
    double tri[3][3];
    memcpy(tri[0], prim->recent[a], sizeof(tri[0]));
    memcpy(tri[1], prim->recent[b], sizeof(tri[0]));
    memcpy(tri[2], prim->recent[c], sizeof(tri[0]));
    IncludeCardProxy(out, tri, casterStarted);
}

static BOOL PrimitiveVertex(TerrainBounds *out, Primitive *prim, const double point[3], BOOL *casterStarted)
{
    if (prim->type < 0) {
        return FALSE;
    }
    if (prim->count < 4) {
        memcpy(prim->recent[prim->count], point, sizeof(prim->recent[0]));
    } else {
        memmove(prim->recent[0], prim->recent[1], sizeof(prim->recent) - sizeof(prim->recent[0]));
        memcpy(prim->recent[3], point, sizeof(prim->recent[0]));
    }
    prim->count++;
    u32 n = prim->count;
    if (prim->type == 0 && n % 3 == 0) { // triangles
        int base = n == 3 ? 0 : 1;
        PrimitiveTriangle(out, prim, base, base + 1, base + 2, casterStarted);
    } else if (prim->type == 1 && n % 4 == 0) { // quads
        PrimitiveTriangle(out, prim, 0, 1, 2, casterStarted);
        PrimitiveTriangle(out, prim, 0, 2, 3, casterStarted);
    } else if (prim->type == 2 && n >= 3) { // triangle strip
        int base = n == 3 ? 0 : 1;
        PrimitiveTriangle(out, prim, base, base + 1, base + 2, casterStarted);
    } else if (prim->type == 3 && n >= 4 && n % 2 == 0) { // quad strip
        PrimitiveTriangle(out, prim, 0, 1, 3, casterStarted);
        PrimitiveTriangle(out, prim, 0, 3, 2, casterStarted);
    }
    return TRUE;
}

static int CommandParams(u8 command)
{
    switch (command) {
    case 0x00: case 0x41: return 0; // NOP, END
    case 0x20: case 0x21: case 0x22: // colour, normal, texcoord
    case 0x24: case 0x25: case 0x26: case 0x27: case 0x28: case 0x40: return 1;
    case 0x23: return 2; // VTX_16
    default: return -1;
    }
}

static BOOL ShapeBounds(const u8 *dl, u32 size, double scale, TerrainBounds *out, BOOL *started, BOOL *casterStarted)
{
    Primitive prim = { -1, 0, { { 0 } } };
    s32 pos[3] = { 0, 0, 0 };
    BOOL haveVertex = FALSE;
    u32 offset = 0;
    if (size == 0) {
        return TRUE; // an empty shape draws nothing
    }
    if (size % 4 != 0) {
        return FALSE;
    }
    while (offset < size) {
        const u8 *commands = dl + offset;
        offset += 4;
        for (int i = 0; i < 4; i++) {
            u8 command = commands[i];
            int params = CommandParams(command);
            if (params < 0 || !Span(size, offset, (u32)params * 4)) {
                return FALSE;
            }
            u32 p[2] = { params > 0 ? Read32(dl + offset) : 0, params > 1 ? Read32(dl + offset + 4) : 0 };
            offset += (u32)params * 4;
            if (command == 0x40) {
                prim.type = (int)(p[0] & 3);
                prim.count = 0;
                continue;
            }
            if (command == 0x41) {
                prim.type = -1;
                continue;
            }
            if (command < 0x23 || command > 0x28) {
                continue;
            }
            // A shape whose first vertex leans on the previous list would
            // move when its neighbour is skipped, so it is not provable.
            if (!haveVertex && command != 0x23 && command != 0x24) {
                return FALSE;
            }
            haveVertex = TRUE;
            if (command == 0x23) {
                pos[0] = SignExtend(p[0], 16); pos[1] = SignExtend(p[0] >> 16, 16); pos[2] = SignExtend(p[1], 16);
            } else if (command == 0x24) {
                pos[0] = SignExtend(p[0], 10) * 64; pos[1] = SignExtend(p[0] >> 10, 10) * 64; pos[2] = SignExtend(p[0] >> 20, 10) * 64;
            } else if (command == 0x25) {
                pos[0] = SignExtend(p[0], 16); pos[1] = SignExtend(p[0] >> 16, 16);
            } else if (command == 0x26) {
                pos[0] = SignExtend(p[0], 16); pos[2] = SignExtend(p[0] >> 16, 16);
            } else if (command == 0x27) {
                pos[1] = SignExtend(p[0], 16); pos[2] = SignExtend(p[0] >> 16, 16);
            } else {
                for (int a = 0; a < 3; a++) {
                    pos[a] = SignExtend((u32)(pos[a] + SignExtend(p[0] >> (10 * a), 10)), 16);
                }
            }
            double point[3] = { pos[0] * scale, pos[1] * scale, pos[2] * scale };
            Include(out->lo, out->hi, point, started);
            Include(out->casterLo, out->casterHi, point, casterStarted);
            out->vertices++;
            if (!PrimitiveVertex(out, &prim, point, casterStarted)) {
                return FALSE;
            }
        }
    }
    return offset == size && haveVertex && prim.type < 0;
}

BOOL TerrainBounds_Compute(const u8 *model, u32 size, TerrainBounds *out)
{
    memset(out, 0, sizeof(*out));
    if (model == NULL || !Span(size, 0, MODEL_NODE_INFO_OFFSET)) {
        return FALSE;
    }
    u32 modelSize = Read32(model);
    u32 ofsSbc = Read32(model + 4);
    u32 ofsMat = Read32(model + 8);
    u32 ofsShp = Read32(model + 12);
    if (modelSize > size || modelSize < MODEL_NODE_INFO_OFFSET) {
        return FALSE;
    }
    size = modelSize;
    const u8 *info = model + MODEL_INFO_OFFSET;
    u32 numNode = info[3], numMat = info[4], numShp = info[5];
    s32 posScale = (s32)Read32(info + 8);
    s32 boxPosScale = (s32)Read32(info + 36);
    if (posScale <= 0 || boxPosScale <= 0) {
        return FALSE;
    }
    double boxScale = (double)boxPosScale / 4096.0 / 4096.0;
    for (int i = 0; i < 3; i++) {
        double extent = SignExtend(Read16(info + 30 + 2 * i), 16) * boxScale;
        if (extent < 0.0) {
            return FALSE;
        }
        out->headerLo[i] = SignExtend(Read16(info + 24 + 2 * i), 16) * boxScale;
        out->headerHi[i] = out->headerLo[i] + extent;
    }

    if (info[0] != 0 || numNode != 1 || numMat == 0 || numShp == 0) {
        return FALSE;
    }
    u32 count, offsets[256];
    if (!DictOffsets(model, size, MODEL_NODE_INFO_OFFSET, &count, offsets, 256) || count != 1) {
        return FALSE;
    }
    // The one node the simple models carry: identity, on matrix stack 0.
    static const u8 identityNode[4] = { 0x07, 0xf8, 0x00, 0x10 };
    if (!Span(size, (u64)MODEL_NODE_INFO_OFFSET + offsets[0], 4)
        || memcmp(model + MODEL_NODE_INFO_OFFSET + offsets[0], identityNode, 4) != 0) {
        return FALSE;
    }

    // Scene code: describe node 0, visit it, scale positions, then nothing
    // but material and shape draws until the scale comes off and it returns.
    if (ofsSbc >= ofsMat || !Span(size, ofsSbc, ofsMat - ofsSbc)) {
        return FALSE;
    }
    const u8 *sbc = model + ofsSbc;
    u32 sbcSize = ofsMat - ofsSbc;
    static const u8 prefix[9] = { 0x26, 0, 0, 0, 0, 0x02, 0, 0x01, 0x0b };
    if (sbcSize < 11 || memcmp(sbc, prefix, sizeof(prefix)) != 0) {
        return FALSE;
    }
    u32 at = sizeof(prefix);
    BOOL drewShape = FALSE;
    while (at < sbcSize && sbc[at] != 0x2b) {
        u8 command = sbc[at];
        if (at + 2 > sbcSize) {
            return FALSE;
        }
        if (command == 0x04 || command == 0x24 || command == 0x44) {
            if (sbc[at + 1] >= numMat) return FALSE;
        } else if (command == 0x05) {
            if (sbc[at + 1] >= numShp) return FALSE;
            drewShape = TRUE;
        } else {
            return FALSE;
        }
        at += 2;
    }
    if (!drewShape || at + 2 > sbcSize || sbc[at] != 0x2b || sbc[at + 1] != 0x01) {
        return FALSE;
    }

    if (!DictOffsets(model, size, ofsShp, &count, offsets, 256) || count != numShp) {
        return FALSE;
    }
    double scale = (double)posScale / 4096.0 / 4096.0;
    BOOL started = FALSE, casterStarted = FALSE;
    for (u32 i = 0; i < count; i++) {
        u64 shape64 = (u64)ofsShp + offsets[i];
        if (!Span(size, shape64, 16)) {
            return FALSE;
        }
        u32 shape = (u32)shape64;
        if (Read32(model + shape + 4) & 0x8) {
            return FALSE; // a restored matrix is a transform this proof doesn't cover
        }
        u64 dl64 = (u64)shape + Read32(model + shape + 8);
        if (!Span(size, dl64, 0)) {
            return FALSE;
        }
        u32 dl = (u32)dl64;
        u32 dlSize = Read32(model + shape + 12);
        if (!Span(size, dl, dlSize) || !ShapeBounds(model + dl, dlSize, scale, out, &started, &casterStarted)) {
            return FALSE;
        }
    }
    return started && out->vertices > 0;
}
