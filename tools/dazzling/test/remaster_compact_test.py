#!/usr/bin/env python3
"""Compact remaster attachments have to produce the legacy picture exactly.

Usage: python3 tools/dazzling/test/remaster_compact_test.py [build-dir] [-j N]

Each scene renders twice through the SDL GPU backend, once with
SIM_FX_REMASTER_COMPACT=1 and once with =0, and the screenshots must match
byte for byte. The log lines also prove which set really got allocated, so
an identical pair can't pass by compact mode never engaging: the last
allocation line has to name every attachment at the requested scale
exactly, so a wrong size or a post-resize fallback fails even when the
pixels happen to match. One scene also drops a latched swap, which leaves
the next frame without a clear; its stock replay loads the shared depth
the remaster frame wrote, with the field's intersecting walls, roofs and
character as the geometry that would show through if that depth were
stale. Software
Vulkan makes this slow, which is why the internal scale stays at 2 and the
games run in parallel.
"""
import concurrent.futures
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import run as runner  # noqa: E402

BUILD = "build_linux_dev"
JOBS = 4
for arg in sys.argv[1:]:
    if arg.startswith("-j"):
        JOBS = int(arg[2:] or 4)
    else:
        BUILD = arg

# The debug views are the point: position, normal and class read the compact
# G-buffer directly, shadow and emissive read what lighting made of it, and
# the plain scenes cover bloom, tilt-shift, motes and the grade.
SCENES = [(name, {"SIM_FX_REMASTER_DEBUG": name}, [])
          for name in ("pos", "normal", "class", "shadow", "emissive")]
SCENES += [
    ("jubilife", {}, []),
    ("water", {}, [{"cmd": "warp", "map": "MAP_HEADER_LAKE_VERITY", "x": 10,
                    "z": 10, "dir": "DIR_SOUTH"},
                   {"cmd": "step", "frames": 180}]),
    ("resize", {}, [{"cmd": "set_config", "InternalResolutionScale": 3},
                    {"cmd": "step", "frames": 60}]),
    ("depth", {}, []),    # handled in render: clear/no-swap, then stock LOAD
    ("fault", {"SIM_TEST_DEPTH_FAIL": "1", "SIM_GPU_DEBUG": "1"}, []),
]

FAULT_SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <SDL3/SDL_gpu.h>
#include <stdlib.h>
typedef SDL_GPUTexture *(*Fn)(SDL_GPUDevice *, const SDL_GPUTextureCreateInfo *);
SDL_GPUTexture *SDL_CreateGPUTexture(SDL_GPUDevice *d,
                                     const SDL_GPUTextureCreateInfo *i) {
    if (getenv("SIM_TEST_DEPTH_FAIL") &&
        (i->usage & SDL_GPU_TEXTUREUSAGE_DEPTH_STENCIL_TARGET) &&
        i->height == 384 && i->width == 512)
        return 0;   /* the private geometry depth, and nothing else */
    return ((Fn)dlsym(RTLD_NEXT, "SDL_CreateGPUTexture"))(d, i);
}
"""


def extent_line(compact, scale):
    w, h, half = 256 * scale, 384 * scale, 192 * scale
    rows = half if compact else h
    depth = f"{w}x{half}" if compact else "0x0"
    return (f"fx_remaster: compact={int(compact)} colour={w}x{rows} "
            f"position={w}x{rows} normal={w}x{rows} class={w}x{rows} "
            f"depth={depth} target={w}x{h} half=0")


# The last allocation each scene should report, compact run first. The
# dropped-swap and failed-depth scenes end stacked on purpose.
EXPECTED = {name: (extent_line(True, 2), extent_line(False, 2))
            for name, _, _ in SCENES}
EXPECTED["resize"] = (extent_line(True, 3), extent_line(False, 3))
EXPECTED["depth"] = (extent_line(False, 2), extent_line(False, 2))
EXPECTED["fault"] = (extent_line(False, 2), extent_line(False, 2))


def render(job):
    tmp, name, env, steps, compact = job
    label = f"remaster-{name}-{compact}"
    e = {"SIM_RENDERER": "gpu", "SIM_FX_REMASTER": "1",
         "SIM_FX_REMASTER_LOG": "1", "SIM_FX_REMASTER_COMPACT": compact}
    e.update(env)
    trigger = os.path.join(tmp, label + ".drop")
    if name == "depth":
        e["SIM_DEBUG_G3_DROP_SWAP_FILE"] = trigger
    if name == "fault" and compact == "1":
        e["LD_PRELOAD"] = os.path.join(tmp, "gpufault.so")
    work = os.path.join(tmp, "work")
    os.makedirs(work, exist_ok=True)
    client = runner.GameClient(f"{BUILD}/main", work, label, env_extra=e,
                               config_extra={"InternalResolutionScale": "2"})
    try:
        client.cmd({"cmd": "import_save",
                    "path": os.path.abspath("tools/dazzling/test/fixtures/fixture_field.sav")})
        client.cmd({"cmd": "step", "frames": 900})
        for _ in range(60):
            state = client.cmd({"cmd": "state"})
            if state.get("app") == "field" and state.get("field_ready"):
                break
            client.cmd({"cmd": "press", "keys": ["A"], "frames": 10})
            client.cmd({"cmd": "step", "frames": 60})
        client.cmd({"cmd": "step", "frames": 120})
        for cmd in steps:
            client.cmd(cmd)
        if name == "depth":
            # Walk first, so the camera and character aren't where any
            # earlier frame left them and stale depth has somewhere to show.
            client.cmd({"cmd": "press", "keys": ["UP"], "frames": 90})
            client.cmd({"cmd": "step", "frames": 30})
            open(trigger, "w").write("drop")
            client.cmd({"cmd": "step", "frames": 1})   # clear, no swap
            client.cmd({"cmd": "step", "frames": 1})   # no clear, stock LOAD
        shot = os.path.join(tmp, label + ".bmp")
        client.cmd({"cmd": "screenshot", "path": shot})
        logs = [l for l in open(client.stderr_path).read().splitlines()
                if "fx_remaster:" in l or "g3_test:" in l]
        return name, compact, hashlib.md5(open(shot, "rb").read()).hexdigest(), logs
    finally:
        try:
            client.cmd({"cmd": "quit"})
        except Exception:
            client.proc.kill()


def main():
    os.chdir(ROOT)
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "gpufault.c")
        open(src, "w").write(FAULT_SHIM)
        subprocess.run(["gcc", "-shared", "-fPIC", "-w", src, "-ldl",
                        "-o", os.path.join(tmp, "gpufault.so")],
                       check=True, env=os.environ)
        jobs = [(tmp, name, env, steps, c)
                for name, env, steps in SCENES for c in ("1", "0")]
        with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as pool:
            results = list(pool.map(render, jobs))
    by = {(name, c): (digest, logs) for name, c, digest, logs in results}
    for name, _, _ in SCENES:
        compact, legacy = by[(name, "1")], by[(name, "0")]
        final = []
        for run in (compact, legacy):
            lines = [l.strip() for l in run[1] if "fx_remaster:" in l]
            final.append(lines[-1] if lines else "")
        extents = tuple(final) == EXPECTED[name]
        same = compact[0] == legacy[0]
        sequence = True
        if name == "depth":
            for run in (compact, legacy):
                events = [l for l in run[1] if "g3_test:" in l]
                draws = [int(l.split("draws=")[1].split()[0]) for l in events]
                sequence = sequence and len(events) == 2 \
                    and "dropped_swap" in events[0] \
                    and "stock_load" in events[1] \
                    and "clear=0" in events[1] and min(draws) > 20
            # Compact really was on before the dropped swap forced it off.
            sequence = sequence and any(
                extent_line(True, 2) in l for l in compact[1])
        print(f"{name:10} compact {compact[0]} legacy {legacy[0]} "
              f"{'identical' if same else 'DIFFER'} "
              f"extents={'exact' if extents else 'WRONG'} "
              f"sequence={'ok' if sequence else 'WRONG'}")
        if not (same and extents and sequence):
            for log in compact[1] + legacy[1]:
                print(f"           {log}")
            print(f"           want {EXPECTED[name]}")
            failures += 1
    print(f"remaster_compact_test: {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
