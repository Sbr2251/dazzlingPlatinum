#!/usr/bin/env python3
"""Write fielddata/camera_zones.dat from the camera table in field_camera_zones.c.

The table stays where people edit it, in C, with its comments. This tool
cuts out the axis enum, the CameraZone struct and sCameraZones itself,
compiles that slice with the host compiler against the game's own headers,
and runs the little program to write the data file. Nothing here parses C:
the compiler evaluates every F32_DEG_TO_IDX and FX32_CONST exactly as it
does for the game, including fields a zone leaves out, which C zeroes in
both places. A #line directive keeps the original file and line numbers,
so a typo in the table reads as an ordinary compiler error in that file.

File format (little-endian throughout; the reader and its checks live in
src/overlay005/field_camera_zones.c, and a test proves the two agree):

    char magic[4]   "DPCZ"
    u32  version    1
    u32  recordSize bytes per zone record
    u32  count      zones
    u32  mapHeaders MAP_HEADER_COUNT when the file was written
    u32  checksum   FNV-1a 32 over the records
    then `count` records, each:
      u16 mapHeaderID; u8 axis; u8 fadeTiles;
      s16 x0, z0, x1, z1, progressStart, progressEnd;
      s32 pitchDelta, yawDelta, distanceDelta, fovDelta, nearDelta,
          farDelta, targetOffsetX, targetOffsetY, targetOffsetZ,
          horizonWeight;
      u8 gen5Only; u8 reserved[3] (zero)

Usage: camera_zones_dat.py SOURCE_ROOT OUTPUT [GENERATED_INCLUDE_DIR] [-- CC ...]
GENERATED_INCLUDE_DIR holds nitro/fx/fx_const.h from the build
(subprojects/libntr/gen under the build root); without it the tool
looks for one in a build_* folder beside the source.
The compiler after -- is meson's native C compiler when the build calls
this; without it the tool finds $CC, cc, clang or gcc.
"""

import os
import shutil
import subprocess
import sys
import tempfile

SERIALIZER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static FILE *sOut;
static unsigned int sHash = 2166136261u;
static int sHashing;

static void Put(const void *bytes, size_t count)
{
    const unsigned char *p = (const unsigned char *)bytes;
    if (fwrite(p, 1, count, sOut) != count) {
        fprintf(stderr, "camera_zones_dat: cannot write the data file\n");
        exit(1);
    }
    if (sHashing) {
        for (size_t i = 0; i < count; i++) {
            sHash ^= p[i];
            sHash *= 16777619u;
        }
    }
}

static void PutU8(unsigned int v) { unsigned char b = (unsigned char)v; Put(&b, 1); }
static void PutU16(unsigned int v)
{
    unsigned char b[2] = { (unsigned char)v, (unsigned char)(v >> 8) };
    Put(b, 2);
}
static void PutU32(unsigned int v)
{
    unsigned char b[4] = { (unsigned char)v, (unsigned char)(v >> 8),
        (unsigned char)(v >> 16), (unsigned char)(v >> 24) };
    Put(b, 4);
}
static void PutZone(const CameraZone *z)
{
    PutU16(z->mapHeaderID);
    PutU8(z->axis);
    PutU8(z->fadeTiles);
    PutU16((unsigned int)(unsigned short)z->x0);
    PutU16((unsigned int)(unsigned short)z->z0);
    PutU16((unsigned int)(unsigned short)z->x1);
    PutU16((unsigned int)(unsigned short)z->z1);
    PutU16((unsigned int)(unsigned short)z->progressStart);
    PutU16((unsigned int)(unsigned short)z->progressEnd);
    PutU32((unsigned int)z->pitchDelta);
    PutU32((unsigned int)z->yawDelta);
    PutU32((unsigned int)z->distanceDelta);
    PutU32((unsigned int)z->fovDelta);
    PutU32((unsigned int)z->nearDelta);
    PutU32((unsigned int)z->farDelta);
    PutU32((unsigned int)z->targetOffsetX);
    PutU32((unsigned int)z->targetOffsetY);
    PutU32((unsigned int)z->targetOffsetZ);
    PutU32((unsigned int)z->horizonWeight);
    PutU8(z->gen5Only ? 1 : 0);
    PutU8(0); PutU8(0); PutU8(0);
}

int main(int argc, char **argv)
{
    unsigned int count = (unsigned int)(sizeof(sCameraZones) / sizeof(sCameraZones[0]));
    if (argc < 2) return 2;
    sOut = fopen(argv[1], "wb");
    if (sOut == NULL) {
        fprintf(stderr, "camera_zones_dat: cannot open %s\n", argv[1]);
        return 1;
    }
    /* The checksum sits in the header, so hash the records into the void
     * first by writing them after a placeholder and seeking back. */
    Put("DPCZ", 4);
    PutU32(1);
    PutU32(60);
    PutU32(count);
    PutU32((unsigned int)MAP_HEADER_COUNT);
    long checksumAt = ftell(sOut);
    PutU32(0);
    sHashing = 1;
    for (unsigned int i = 0; i < count; i++) PutZone(&sCameraZones[i]);
    sHashing = 0;
    if (fseek(sOut, checksumAt, SEEK_SET) != 0) return 1;
    PutU32(sHash);
    return fclose(sOut) == 0 ? 0 : 1;
}
"""


def extract(source):
    """The macro line, the enum/struct/table slice, and its first line."""
    lines = source.splitlines(keepends=True)
    macro = next((l for l in lines if l.startswith("#define F32_DEG_TO_IDX")), None)
    start = next(i for i, l in enumerate(lines) if l.startswith("enum CameraZoneAxis"))
    table = next(i for i, l in enumerate(lines) if "sCameraZones[]" in l)
    end = next(i for i in range(table, len(lines)) if lines[i].rstrip() == "};")
    if macro is None:
        raise SystemExit("camera_zones_dat: field_camera_zones.c has no F32_DEG_TO_IDX macro")
    return macro, "".join(lines[start:end + 1]), start + 1


def main():
    args = sys.argv[1:]
    compiler = []
    if "--" in args:
        cut = args.index("--")
        compiler, args = args[cut + 1:], args[:cut]
    if len(args) not in (2, 3):
        print("usage: camera_zones_dat.py SOURCE_ROOT OUTPUT [GENERATED_INCLUDE_DIR] [-- CC ...]",
              file=sys.stderr)
        return 2
    root, output = os.path.abspath(args[0]), os.path.abspath(args[1])
    generated = os.path.abspath(args[2]) if len(args) == 3 else None
    if generated is None:
        for name in sorted(os.listdir(root)):
            candidate = os.path.join(root, name, "subprojects/libntr/gen")
            if name.startswith("build_") and os.path.exists(
                    os.path.join(candidate, "nitro/fx/fx_const.h")):
                generated = candidate
                break
    if generated is None or not os.path.exists(os.path.join(generated, "nitro/fx/fx_const.h")):
        print("camera_zones_dat: nitro/fx/fx_const.h is not under %s; build the game once first"
              % (generated or "any build_* folder"), file=sys.stderr)
        return 1
    if not compiler:
        found = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") \
            or shutil.which("gcc")
        if not found:
            print("camera_zones_dat: no host C compiler found (tried $CC, cc, clang, gcc)",
                  file=sys.stderr)
            return 1
        compiler = [found]

    table_path = os.path.join(root, "src/overlay005/field_camera_zones.c")
    macro, slice_text, first_line = extract(open(table_path, encoding="utf-8").read())
    program = "".join([
        "#include <nitro/types.h>\n",
        "#include <nitro/fx/fx.h>\n",
        "#include <nitro/fx/fx_const.h>\n",
        "#include <nitro/fx/fx_trig.h>\n",
        '#include "constants/fieldmap.h"\n',
        macro,
        '#line %d "%s"\n' % (first_line, table_path.replace("\\", "/")),
        slice_text,
        "#line 1 \"camera_zones_dat serializer\"\n",
        SERIALIZER,
    ])

    with tempfile.TemporaryDirectory(prefix="camera-zones-") as work:
        c_path = os.path.join(work, "zones.c")
        exe = os.path.join(work, "zones.exe" if os.name == "nt" else "zones")
        open(c_path, "w", encoding="utf-8").write(program)
        # -Werror=implicit-function-declaration and friends stay at the
        # compiler's defaults on purpose: the slice is declarations only,
        # and a name the table invents should fail here, with its line.
        build = subprocess.run(compiler + [
            "-std=c99", "-O0",
            "-I", os.path.join(root, "include"),
            "-I", os.path.join(root, "subprojects/libntr/include"),
            "-I", generated,
            c_path, "-o", exe])
        if build.returncode != 0:
            print("camera_zones_dat: the camera table in "
                  "src/overlay005/field_camera_zones.c did not compile; "
                  "the compiler error above names the line", file=sys.stderr)
            return 1
        os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
        # Write beside the target and rename, so a running game never reads
        # half a camera file. The rename also leaves any mapping of the old
        # file pointing at the old bytes.
        tmp = output + ".tmp%d" % os.getpid()
        run = subprocess.run([exe, tmp])
        if run.returncode != 0:
            if os.path.exists(tmp):
                os.unlink(tmp)
            return 1
        os.replace(tmp, output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
