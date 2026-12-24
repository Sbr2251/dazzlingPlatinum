#!/usr/bin/env python3
"""Asset check for verified terrain bounds (no game build needed).

Compiles the real src/terrain_bounds.c and runs it over every checked-in
land model. The runtime uses this same parser when a block loads, so a
changed asset either proves its new bounds here or draws unculled; the
forged cases at the end cover both answers. Header boxes are reported
rather than trusted, because they are short on many simple models.

Usage: python3 tools/dazzling/test/test_terrain_bounds.py
"""
import glob
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "lake_verity"))
import nsbmd  # noqa: E402

HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "terrain_bounds.h"
int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        FILE *f = fopen(argv[i], "rb");
        if (!f) return 2;
        fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
        u8 *d = malloc(n ? n : 1);
        if (fread(d, 1, n, f) != (size_t)n) return 2;
        fclose(f);
        TerrainBounds b;
        int ok = TerrainBounds_Compute(d, (u32)n, &b);
        printf("%s %d", argv[i], ok);
        if (ok) {
            for (int a = 0; a < 3; a++) printf(" %.9g %.9g", b.lo[a], b.hi[a]);
            for (int a = 0; a < 3; a++) printf(" %.9g %.9g", b.casterLo[a], b.casterHi[a]);
            for (int a = 0; a < 3; a++) printf(" %.9g %.9g", b.headerLo[a], b.headerHi[a]);
            printf(" %u %u", b.vertices, b.cardTriangles);
        }
        printf("\n");
        free(d);
    }
    return 0;
}
"""


def model_bytes(path):
    data = nsbmd.map_model_bytes(path)
    secs = nsbmd.read_container(data)
    ents, _ = nsbmd.dict_entries(data, secs["MDL0"] + 8)
    assert len(ents) == 1, path
    at = secs["MDL0"] + struct.unpack("<I", ents[0][1])[0]
    return data[at:at + struct.unpack_from("<I", data, at)[0]]


def main():
    paths = sorted(glob.glob(os.path.join(ROOT, "res/field/mapmodels/data/map_data_*.bin")))
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "harness.c")
        open(src, "w").write(HARNESS)
        os.makedirs(os.path.join(tmp, "nitro"))
        open(os.path.join(tmp, "nitro/types.h"), "w").write(
            "#pragma once\n#include <stdint.h>\n"
            "typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;\n"
            "typedef int8_t s8; typedef int16_t s16; typedef int32_t s32; typedef int BOOL;\n"
            "#define TRUE 1\n#define FALSE 0\n")
        exe = os.path.join(tmp, "bounds")
        subprocess.run(["cc", "-std=c99", "-O2", "-Wall", "-Wextra", "-Wno-unused-parameter",
                        "-I", tmp, "-I", os.path.join(ROOT, "include"), src,
                        os.path.join(ROOT, "src/terrain_bounds.c"), "-lm", "-o", exe], check=True)
        files, ids = [], []
        models = {}
        for path in paths:
            mid = int(re.search(r"(\d+)\.bin$", path).group(1))
            models[mid] = model_bytes(path)
            f = os.path.join(tmp, f"{mid}.mdl")
            open(f, "wb").write(models[mid])
            files.append(f); ids.append(mid)

        def run(files):
            out = subprocess.run([exe] + files, check=True, capture_output=True, text=True).stdout
            rows = {}
            for line in out.splitlines():
                parts = line.split()
                rows[os.path.basename(parts[0])] = parts[1:]
            return rows

        rows = run(files)
        verified = {}
        for mid in ids:
            parts = rows[f"{mid}.mdl"]
            if parts[0] == "1":
                nums = [float(x) for x in parts[1:19]]
                verified[mid] = {"lo": nums[0:6:2], "hi": nums[1:6:2],
                                 "caster_lo": nums[6:12:2], "caster_hi": nums[7:12:2],
                                 "header_lo": nums[12:18:2], "header_hi": nums[13:18:2],
                                 "vertices": int(parts[19]), "cards": int(parts[20])}
        short = [m for m, b in verified.items()
                 if any(b["lo"][a] < b["header_lo"][a] - 1e-9 or b["hi"][a] > b["header_hi"][a] + 1e-9 for a in range(3))]
        worst = max(max(b["header_lo"][a] - b["lo"][a], b["hi"][a] - b["header_hi"][a])
                    for b in verified.values() for a in range(3))
        cards = [m for m, b in verified.items() if b["cards"]]
        proxy = max(max(b["lo"][a] - b["caster_lo"][a], b["caster_hi"][a] - b["hi"][a])
                    for b in verified.values() for a in range(3))
        print(f"{len(paths)} models: {len(verified)} verified, {len(paths) - len(verified)} draw unculled")
        print(f"header box short on {len(short)} verified models, by at most {worst:.5f} world units")
        print(f"{len(cards)} verified models carry card-like triangles; "
              f"their upright proxies reach {proxy:.3f} units past the drawn bounds")
        for mid in (617, 639, 679, 686):
            b = verified[mid]
            print(f"map {mid}: lo={b['lo']} hi={b['hi']} vertices={b['vertices']}")
        assert len(paths) == 690 and len(verified) == 636, (len(paths), len(verified))
        assert len(short) == 292 and abs(worst - 0.03125) < 1e-9
        assert verified[679]["hi"][1] == 273 and verified[639]["hi"][0] > 387
        assert verified[686]["hi"][0] - verified[686]["lo"][0] == 832
        assert 71 not in verified, "a transformed model must draw"

        # A changed asset proves its new bounds or falls back. Shrinking the
        # header changes nothing, because nothing trusts it; moving the
        # scale moves the bounds; a transform, a matrix command and a
        # truncation all draw.
        base = bytearray(models[0])
        cases = {}
        m = bytearray(base); struct.pack_into("<6h", m, 0x14 + 24, 0, 0, 0, 1, 1, 1); cases["header"] = m
        m = bytearray(base); struct.pack_into("<i", m, 0x14 + 8, struct.unpack_from("<i", m, 0x14 + 8)[0] * 2); cases["scaled"] = m
        m = bytearray(base); m[struct.unpack_from("<I", m, 4)[0] + 9] = 0x06; cases["transform"] = m
        cases["truncated"] = base[:-16]
        forged = []
        for name, data in cases.items():
            f = os.path.join(tmp, name + ".mdl"); open(f, "wb").write(data); forged.append(f)
        got = run(forged)
        assert got["header.mdl"][0] == "1" and got["header.mdl"][1:7] == rows["0.mdl"][1:7], got["header.mdl"]
        assert got["scaled.mdl"][0] == "1" and abs(float(got["scaled.mdl"][2]) - 2 * float(rows["0.mdl"][2])) < 1e-6
        assert got["transform.mdl"][0] == "0" and got["truncated.mdl"][0] == "0"
        print("changed assets: new bounds where provable, unculled where not")
    print("terrain bounds: all checks passed")


if __name__ == "__main__":
    main()
