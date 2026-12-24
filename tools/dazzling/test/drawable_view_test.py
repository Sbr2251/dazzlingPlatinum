#!/usr/bin/env python3
"""Inject a denser drawable into the running game and compare readbacks.

Usage: python3 tools/dazzling/test/drawable_view_test.py [build-dir]

High pixel density stays off, so no real display gives the GPU backend a
drawable larger than the logical window. This preloads a shim that scales
SDL_GetWindowSizeInPixels instead, which is the same mismatch through the
same call, and renders one deterministic title frame in an odd-sized
letterboxed window with the touch overlay up. The 2x readback has to be
twice the size with its content in twice the place, every overlay included;
before the conversion the composite sat in a corner at logical size while
the normalized overlays stretched over the whole target.
"""
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import run as runner  # noqa: E402

SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
typedef int (*Fn)(void *, int *, int *);
int SDL_GetWindowSizeInPixels(void *w, int *x, int *y) {
    int r = ((Fn)dlsym(RTLD_NEXT, "SDL_GetWindowSizeInPixels"))(w, x, y);
    const char *e = getenv("SIM_TEST_DENSITY");
    int d = e ? atoi(e) : 100;
    if (x && *x > 0) *x = *x * d / 100;
    if (y && *y > 0) *y = *y * d / 100;
    return r;
}
"""


def read_bmp(path):
    data = open(path, "rb").read()
    offset = struct.unpack("<I", data[10:14])[0]
    w, h = struct.unpack("<ii", data[18:26])
    bpp = struct.unpack("<H", data[28:30])[0]
    stride = ((w * bpp // 8) + 3) // 4 * 4
    rows = []
    for y in range(abs(h)):
        row = offset + y * stride
        rows.append([data[row + x * (bpp // 8):row + x * (bpp // 8) + 3]
                     for x in range(w)])
    if h > 0:
        rows.reverse()          # BMP file rows are bottom-up
    return w, abs(h), rows


def content(rows):
    points = [(x, y) for y, row in enumerate(rows)
              for x, p in enumerate(row) if any(v > 16 for v in p)]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys)), len(points)


def render(tmp, build, density, shim):
    env = {"SIM_RENDERER": "gpu", "SIM_TOUCHPAD": "1",
           "SIM_TEST_DENSITY": str(density)}
    if density != 100:
        env["LD_PRELOAD"] = shim
    work = os.path.join(tmp, "work")
    os.makedirs(work, exist_ok=True)
    # An odd window around the vertical layout, so the view is letterboxed
    # with odd edges on the axis that matters.
    client = runner.GameClient(
        f"{build}/main", work, f"density{density}", env_extra=env,
        config_extra={"WindowWidth": "801", "WindowHeight": "601"})
    try:
        client.cmd({"cmd": "step", "frames": 900})
        shot = os.path.join(tmp, f"density{density}.bmp")
        client.cmd({"cmd": "screenshot", "path": shot})
        return read_bmp(shot)
    finally:
        try:
            client.cmd({"cmd": "quit"})
        except Exception:
            client.proc.kill()


def main():
    build = sys.argv[1] if len(sys.argv) > 1 else "build_linux_dev"
    os.chdir(ROOT)
    failures = []

    def check(ok, what):
        print(f"{'ok  ' if ok else 'FAIL'} {what}")
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "density.c")
        shim = os.path.join(tmp, "density.so")
        open(src, "w").write(SHIM)
        subprocess.run(["gcc", "-shared", "-fPIC", "-w", src, "-ldl", "-o", shim],
                       check=True)
        w1, h1, rows1 = render(tmp, build, 100, shim)
        w2, h2, rows2 = render(tmp, build, 200, shim)
    box1, n1 = content(rows1)
    box2, n2 = content(rows2)
    print(f"1x {w1}x{h1} content {box1} ({n1} px)")
    print(f"2x {w2}x{h2} content {box2} ({n2} px)")
    check((w2, h2) == (w1 * 2, h1 * 2), "readback follows the drawable size")
    for i, name in enumerate(("left", "top", "right", "bottom")):
        check(abs(box2[i] - box1[i] * 2) <= 2,
              f"content {name} edge doubles ({box1[i]} -> {box2[i]})")
    check(3.4 < n2 / n1 < 4.6, f"content area quadruples ({n2 / n1:.2f}x)")

    # Sampling the dense readback back down has to give the 1x picture, bar
    # the filtering the larger target legitimately changes.
    same = total = 0
    for y in range(h1):
        for x in range(w1):
            a, b = rows1[y][x], rows2[2 * y + 1][2 * x + 1]
            total += 1
            same += all(abs(a[i] - b[i]) <= 24 for i in range(3))
    print(f"downsampled agreement {same / total:.3%}")
    check(same / total > 0.95, "the dense frame is the same picture")
    print(f"drawable_view_test.py: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
