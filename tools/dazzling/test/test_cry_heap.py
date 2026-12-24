#!/usr/bin/env python3
"""Unit tests for the build-time cry heap check (tools/nitrosfx/check_cry_heap.py).

Usage: python3 tools/dazzling/test/test_cry_heap.py [--sdat BUILD/res/sound/pl_sound_data.sdat]

The allocator model is checked on its own, so most of this runs without a
build. When a built archive is available the test also runs the real check
over it, then patches copies of it to prove the check rejects both the heap
size the DS shipped and a single cry grown past the slot.
"""

import argparse
import importlib.util
import json
import os
import struct
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
spec = importlib.util.spec_from_file_location(
    "check_cry_heap", os.path.join(ROOT, "tools", "nitrosfx", "check_cry_heap.py"))
cry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cry)

FAILURES = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + ((" -- " + detail) if detail and not condition else ""))
    if not condition:
        FAILURES.append(name)


def model_tests():
    # The heads alone: the heap region carries NNSSndHeap, the frame heap's
    # two heads and the first section, and nothing else.
    check("empty heap still pays for its heads", cry.heap_required([]) == 32 + 72 + 24 + 40)

    # One 76-byte bank. The block starts at the next 32-byte boundary after
    # the heads (which sit 40 bytes into an aligned block), then costs its
    # header plus 76 and 32 reserved bytes rounded up to 32.
    heads = 40 + 32 + 72 + 24 + 40
    expected = cry.round_up(heads, 32) + 96 + cry.round_up(76 + 32, 32) - 40
    check("one file pays alignment, header and reserved bytes",
          cry.heap_required([76]) == expected, "%d != %d" % (cry.heap_required([76]), expected))

    # Jynx, the cry an archive-size-only estimate called fine: its wave
    # archive is 23,600 bytes, yet the whole cold load needs more than the
    # old 24,200-byte slot. The game agrees, and refuses to start it there.
    jynx = cry.heap_required([76, 23600, 44])
    check("Jynx needs 24,344 bytes, not 23,600", jynx == 24344, str(jynx))
    check("Jynx does not fit the old slot", jynx > 24200)
    check("the largest cry fits the new slot",
          cry.heap_required([76, 33848, 44]) == 34584 <= 65536)

    # Order matters only through alignment, and every extra file costs at
    # least a header, so a second wave archive can never be free.
    check("an extra file always costs something",
          cry.heap_required([76, 1000, 44]) > cry.heap_required([76, 44]) + 1000)
    check("a one-byte file still rounds up",
          cry.heap_required([1]) == cry.heap_required([32]))


def run_check(sdat_path, heap_size=None):
    argv = ["--json", os.path.join(ROOT, "res", "sound", "pl_sound_data.json"),
            "--sdat", sdat_path]
    if heap_size is not None:
        argv += ["--heap-size", str(heap_size)]
    return cry.main(argv)


def archive_tests(sdat_path):
    with open(os.path.join(ROOT, "res", "sound", "pl_sound_data.json")) as f:
        sound = json.load(f)
    with open(sdat_path, "rb") as f:
        data = f.read()
    heap_size, cries = cry.check(sound, cry.Sdat(data))
    check("the archive carries the new slot size", heap_size == 65536, str(heap_size))
    check("every wired cry is checked, forms included",
          len(cries) == sum(1 for b in sound["bankInfo"] if (b.get("name") or "").startswith("BANK_PV"))
          and any(c[0] == "BANK_PV516_SKY" for c in cries), str(len(cries)))
    check("each cry carries its bank, its wave and the shared sequence",
          all(len(parts) >= 3 and parts[-1][0].endswith("SEQ_PV001.sseq")
              for _n, _f, _r, parts in cries))
    check("the real archive passes", run_check(sdat_path) == 0)
    check("the check rejects the old slot size", run_check(sdat_path, 24200) == 1)

    with tempfile.TemporaryDirectory() as tmp:
        # Grow one cry's wave archive past the slot in the FAT, which is
        # exactly the size the loader would try to allocate.
        patched = bytearray(data)
        sdat = cry.Sdat(data)
        bank_no = next(i for i, b in enumerate(sound["bankInfo"])
                       if b.get("fileName") == "brambleghast/cry.sbnk")
        wave_no = struct.unpack_from("<hhhh", data, sdat.entries(2)[bank_no] + 4)[0]
        file_id = struct.unpack_from("<I", data, sdat.entries(3)[wave_no])[0] & 0xFFFFFF
        struct.pack_into("<I", patched, sdat.fat + 12 + 16 * file_id + 4, heap_size)
        path = os.path.join(tmp, "oversized.sdat")
        with open(path, "wb") as f:
            f.write(patched)
        check("the check rejects one oversized cry", run_check(path) == 1)

        # An archive from another build must not pass quietly either.
        path = os.path.join(tmp, "junk.sdat")
        with open(path, "wb") as f:
            f.write(b"SDAT" + bytes(200))
        try:
            cry.check(sound, cry.Sdat(open(path, "rb").read()))
            check("a malformed archive is refused", False)
        except (ValueError, struct.error, IndexError):
            check("a malformed archive is refused", True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sdat", help="a built pl_sound_data.sdat; found automatically when present")
    args = parser.parse_args()
    model_tests()
    sdat_path = args.sdat
    if not sdat_path:
        for build in ("build_linux_dev", "build_macos", "build_macos_release", "build_linux_release"):
            candidate = os.path.join(ROOT, build, "res", "sound", "pl_sound_data.sdat")
            if os.path.exists(candidate):
                sdat_path = candidate
                break
    if sdat_path:
        archive_tests(sdat_path)
    else:
        print("SKIP archive tests: no built pl_sound_data.sdat found")
    print("test_cry_heap: %s" % ("all passed" if not FAILURES else "%d failed" % len(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
