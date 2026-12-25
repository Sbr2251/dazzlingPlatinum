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
stale. Another flips the real POWCNT register with compact active and
captures both grade destinations through DISPCAPCNT, and a 4x scene joins
the extent check. Scenes under GPU validation also fail on validation
errors, not just on differing pictures. Software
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
    ("halves", {"SIM_GPU_DEBUG": "1"}, []),   # POWCNT switch and capture
    ("scale4", {"SIM_GPU_DEBUG": "1"},
     [{"cmd": "set_config", "InternalResolutionScale": 4},
      {"cmd": "step", "frames": 40}]),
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


def extent_line(compact, scale, half_offset=0):
    w, h, half = 256 * scale, 384 * scale, 192 * scale
    rows = half if compact else h
    depth = f"{w}x{half}" if compact else "0x0"
    return (f"fx_remaster: compact={int(compact)} colour={w}x{rows} "
            f"position={w}x{rows} normal={w}x{rows} class={w}x{rows} "
            f"depth={depth} target={w}x{h} half={half_offset}")


# The last allocation each scene should report, compact run first. The
# dropped-swap and failed-depth scenes end stacked on purpose.
EXPECTED = {name: (extent_line(True, 2), extent_line(False, 2))
            for name, _, _ in SCENES}
EXPECTED["resize"] = (extent_line(True, 3), extent_line(False, 3))
EXPECTED["depth"] = (extent_line(False, 2), extent_line(False, 2))
EXPECTED["fault"] = (extent_line(False, 2), extent_line(False, 2))
EXPECTED["scale4"] = (extent_line(True, 4), extent_line(False, 4))


def render(job):
    tmp, name, env, steps, compact = job
    label = f"remaster-{name}-{compact}"
    e = {"SIM_RENDERER": "gpu", "SIM_FX_REMASTER": "1",
         "SIM_FX_REMASTER_LOG": "1", "SIM_FX_REMASTER_COMPACT": compact}
    e.update(env)
    trigger = os.path.join(tmp, label + ".drop")
    if name == "depth":
        e["SIM_DEBUG_G3_DROP_SWAP_FILE"] = trigger
    display = os.path.join(tmp, label + ".display")
    dump = os.path.join(tmp, label + ".capture")
    if name == "halves":
        e["SIM_DEBUG_DISPLAY_FILE"] = display
        e["SIM_DEBUG_CAPTURE_DUMP"] = dump
        e["SIM_DEBUG_CAPTURE"] = "1"
    if name == "fault" and compact == "1":
        e["LD_PRELOAD"] = os.path.join(tmp, "gpufault.so")
    work = os.path.join(tmp, "work")
    os.makedirs(work, exist_ok=True)
    client = runner.GameClient(f"{BUILD}/main", work, label, env_extra=e,
                               config_extra={"InternalResolutionScale": "2",
                      **({"ScreenLayout": "vertical"} if name == "halves" else {})})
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
        outputs = {}
        if name == "halves":
            def request(text, frames=2):
                open(display, "w").write(text)
                client.cmd({"cmd": "step", "frames": frames})
            def grab(key):
                path = os.path.join(tmp, f"{label}-{key}.bmp")
                client.cmd({"cmd": "screenshot", "path": path})
                data = open(path, "rb").read()
                outputs[key] = hashlib.md5(data).hexdigest()
                if os.environ.get("REMASTER_KEEP"):
                    open(os.path.join(os.environ["REMASTER_KEEP"], f"{label}-{key}.bmp"), "wb").write(data)
            def captured(key):
                data = open(dump, "rb").read()
                outputs[key] = (hashlib.md5(data).hexdigest(), len(data),
                                sum(1 for b in data if b))
                os.remove(dump)
            request("capture3d")          # the top grade destination itself
            captured("capture-top")
            grab("top")
            request("flip", 60)           # POWCNT bottom, which stays stacked
            request("capture3d")
            captured("capture-bottom")
            grab("bottom")
            request("capture2d")          # and the composited engine capture
            captured("capture-2d")
            request("flip", 60)           # back to the top
            grab("returned")
        shot = os.path.join(tmp, label + ".bmp")
        client.cmd({"cmd": "screenshot", "path": shot})
        stderr = open(client.stderr_path).read().splitlines()
        logs = [l for l in stderr
                if "fx_remaster:" in l or "g3_test:" in l or "display_test:" in l]
        # SDL's verbose validation is chatty about the driver, so only its
        # actual errors count; the injected depth failure is a null texture
        # the game handles, not a validation error.
        errors = [l for l in stderr
                  if "VUID-" in l or "validation error" in l.lower()
                  or "Validation Error" in l]
        return (name, compact, hashlib.md5(open(shot, "rb").read()).hexdigest(),
                logs, outputs, errors)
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
        only = os.environ.get("REMASTER_SCENE")
        scenes = [x for x in SCENES if not only or x[0] == only]
        jobs = [(tmp, name, env, steps, c)
                for name, env, steps in scenes for c in ("1", "0")]
        with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as pool:
            results = list(pool.map(render, jobs))
    by = {(r[0], r[1]): r[2:] for r in results}
    for name, _, _ in scenes:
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
        if name == "halves":
            # Both destinations really happened, at the exact extents, and
            # every picture and capture matches legacy. The switch also
            # has to have changed the screen, or the comparison is vacuous.
            for run, is_compact in ((compact, True), (legacy, False)):
                sequence = sequence \
                    and any(extent_line(False, 2, 384) in l for l in run[1]) \
                    and any(extent_line(is_compact, 2, 0) in l for l in run[1]) \
                    and [l.split("display_test: ")[1] for l in run[1]
                         if "display_test:" in l] == [
                        "capture3d powcnt=1", "powcnt=0", "capture3d powcnt=0",
                        "capture2d powcnt=0", "powcnt=1"] \
                    and run[2]["bottom"] != run[2]["top"] \
                    and all(run[2][k][1] == 256 * 192 * 2 and run[2][k][2] > 10000
                            for k in ("capture-top", "capture-bottom", "capture-2d"))
            sequence = sequence and compact[2] == legacy[2]
            print(f"           halves compact {compact[2]}\n           halves legacy  {legacy[2]}")
        validation = not compact[3] and not legacy[3]
        sequence = sequence and validation
        print(f"{name:10} compact {compact[0]} legacy {legacy[0]} "
              f"{'identical' if same else 'DIFFER'} "
              f"extents={'exact' if extents else 'WRONG'} "
              f"sequence={'ok' if sequence else 'WRONG'}")
        if not (same and extents and sequence):
            for log in compact[1] + legacy[1] + compact[3] + legacy[3]:
                print(f"           {log}")
            print(f"           want {EXPECTED[name]}")
            failures += 1
    print(f"remaster_compact_test: {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
