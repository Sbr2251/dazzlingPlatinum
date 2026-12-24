#!/usr/bin/env python3
"""The fast-forward present throttle in the running game, without headless.

Usage: python3 tools/dazzling/test/present_throttle_test.py [build-dir]

Software Vulkan renders the title at about 25 frames a second, which never
outruns a real refresh, and SDL's offscreen display doesn't report one at
all. A preload shim therefore gives that display a synthetic refresh and
counts swapchain acquisitions, blits and command-buffer submissions at the
SDL boundary, while the game counts its own ticks, interrupts and frames.
The checks that matter are that every tick still submits a full frame, that
only the blit disappears, and that shots, pause and normal speed present
as they always did. Lockstep isn't exercised here because the throttle
refuses it outright; the scenario suite covers that side.
"""
import concurrent.futures
import hashlib
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import run as runner  # noqa: E402

BUILD = sys.argv[1] if len(sys.argv) > 1 else "build_linux_dev"

SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <SDL3/SDL.h>
#include <stdio.h>
#include <stdlib.h>
static long acquisitions, blits, submissions;
typedef const SDL_DisplayMode *(*ModeFn)(SDL_DisplayID);
const SDL_DisplayMode *SDL_GetCurrentDisplayMode(SDL_DisplayID id) {
    const SDL_DisplayMode *m =
        ((ModeFn)dlsym(RTLD_NEXT, "SDL_GetCurrentDisplayMode"))(id);
    const char *e = getenv("SIM_TEST_REFRESH_MILLIHZ");
    if (!m || !e) return m;
    static SDL_DisplayMode copy;
    copy = *m;
    int milli = atoi(e);
    copy.refresh_rate = milli / 1000.0f;
    copy.refresh_rate_numerator = milli;
    copy.refresh_rate_denominator = 1000;
    return &copy;
}
typedef bool (*AcquireFn)(SDL_GPUCommandBuffer *, SDL_Window *,
                          SDL_GPUTexture **, Uint32 *, Uint32 *);
bool SDL_WaitAndAcquireGPUSwapchainTexture(SDL_GPUCommandBuffer *c, SDL_Window *w,
                                           SDL_GPUTexture **t, Uint32 *x, Uint32 *y) {
    acquisitions++;
    return ((AcquireFn)dlsym(RTLD_NEXT,
            "SDL_WaitAndAcquireGPUSwapchainTexture"))(c, w, t, x, y);
}
typedef void (*BlitFn)(SDL_GPUCommandBuffer *, const SDL_GPUBlitInfo *);
void SDL_BlitGPUTexture(SDL_GPUCommandBuffer *c, const SDL_GPUBlitInfo *i) {
    blits++;
    ((BlitFn)dlsym(RTLD_NEXT, "SDL_BlitGPUTexture"))(c, i);
}
typedef bool (*SubmitFn)(SDL_GPUCommandBuffer *);
bool SDL_SubmitGPUCommandBuffer(SDL_GPUCommandBuffer *c) {
    submissions++;
    const char *path = getenv("SIM_TEST_GPU_LOG");
    if (path) {
        FILE *f = fopen(path, "w");   // the debug exit is _exit, so no destructor
        if (f) {
            fprintf(f, "acquisitions=%ld blits=%ld gpu_submissions=%ld\n",
                    acquisitions, blits, submissions);
            fclose(f);
        }
    }
    return ((SubmitFn)dlsym(RTLD_NEXT, "SDL_SubmitGPUCommandBuffer"))(c);
}
"""

# Title runs share one script; the field run imports the fixture save and
# walks, which is where capture, panel and scene transitions come from.
RUNS = {
    "normal": {},
    "ff-off": {"SIM_DEBUG_FF_HOLD": "1"},
    "ff-1.5x": {"SIM_DEBUG_FF_HOLD": "1", "SIM_FAST_FORWARD_SPEED": "1.5",
                "SIM_FF_PRESENT_THROTTLE": "1"},
    "ff-4x": {"SIM_DEBUG_FF_HOLD": "1", "SIM_FAST_FORWARD_SPEED": "4",
              "SIM_FF_PRESENT_THROTTLE": "1"},
    "ff-shots": {"SIM_DEBUG_FF_HOLD": "1", "SIM_FF_PRESENT_THROTTLE": "1",
                 "SIM_DEBUG_SHOT_EVERY": "50"},
    "ff-shots-off": {"SIM_DEBUG_FF_HOLD": "1", "SIM_DEBUG_SHOT_EVERY": "50"},
    "ff-pause": {"SIM_DEBUG_FF_HOLD": "1", "SIM_FF_PRESENT_THROTTLE": "1",
                 "SIM_DEBUG_PAUSE": "200-280"},
    "ff-field": {"SIM_DEBUG_FF_HOLD": "1", "SIM_FF_PRESENT_THROTTLE": "1",
                 "SIM_DEBUG_EXIT_FRAME": "2600"},
}


def render(job):
    tmp, name, extra, shim = job
    work = os.path.join(tmp, "work")
    os.makedirs(work, exist_ok=True)
    run_dir, argv = runner.make_run_dir(
        f"{BUILD}/main", work, name,
        config_extra={"InternalResolutionScale": "1"})
    env = dict(os.environ)
    env.update({"SDL_VIDEO_DRIVER": "offscreen", "SDL_AUDIO_DRIVER": "dummy",
                "LP_NUM_THREADS": "2", "SIM_RENDERER": "gpu", "SIM_G2_GPU": "0",
                "SIM_FF_PRESENT_THROTTLE_LOG": "1", "SIM_TEST_REFRESH_MILLIHZ": "10000",
                "LD_PRELOAD": shim, "SIM_DEBUG_EXIT_FRAME": "600",
                "SIM_FIXED_RTC": "2026-01-01T12:00:00", "SIM_SEED": "12345",
                "SIM_TEST_GPU_LOG": os.path.join(tmp, name + ".gpu")})
    env.update(extra)
    if name.startswith("ff-shots"):
        shots = os.path.join(tmp, "shots-" + name)
        os.makedirs(shots, exist_ok=True)
        env["SIM_DEBUG_SHOT_DIR"] = shots
    if name == "ff-field":
        save = os.path.abspath("tools/dazzling/test/fixtures/fixture_field.sav")
        env["SIM_DEBUG_IMPORT_SAVE"] = f"20:{save}"
        env["SIM_DEBUG_KEYS"] = ",".join(
            [f"{900 + i * 300}:A/10" for i in range(5)] + ["2400:UP/120"])
    for key in ("SIM_HEADLESS", "SIM_CONTROL"):
        env.pop(key, None)
    proc = subprocess.run(argv, cwd=run_dir, env=env, capture_output=True,
                          text=True, timeout=900)
    out = proc.stdout + proc.stderr
    gpu_log = os.path.join(tmp, name + ".gpu")
    if os.path.exists(gpu_log):
        out += open(gpu_log).read()
    counts = {}
    for key, value in re.findall(r"(\w+)=(\d+)", out):
        counts[key] = int(value)
    shots = {}
    if name.startswith("ff-shots"):
        directory = os.path.join(tmp, "shots-" + name)
        shots = {f: hashlib.md5(open(os.path.join(directory, f), "rb").read()).hexdigest()
                 for f in sorted(os.listdir(directory))}
    fps = re.search(r"([\d.]+) fps since frame 100", out)
    return name, counts, shots, float(fps.group(1)) if fps else 0.0, proc.returncode


def main():
    os.chdir(ROOT)
    failures = []

    def check(ok, what):
        print(f"{'ok  ' if ok else 'FAIL'} {what}")
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "refresh.c")
        shim = os.path.join(tmp, "refresh.so")
        open(src, "w").write(SHIM)
        subprocess.run(["gcc", "-shared", "-fPIC", "-w", src, "-ldl", "-o", shim],
                       check=True, env=os.environ)
        jobs = [(tmp, name, env, shim) for name, env in RUNS.items()]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = {r[0]: r for r in pool.map(render, jobs)}

    for name, (_, counts, shots, fps, rc) in results.items():
        print(f"{name:12} {fps:5.1f} fps shots={len(shots)} {counts}")
        check(rc == 0, f"{name} exited cleanly")
        # Every tick ran its interrupts and submitted a full frame, whatever
        # presentation decided. The exit frame itself never reaches the
        # counter, which is the one-tick difference from the interrupts.
        # A shot on the exit frame presents inside the debug hook, just
        # before that frame reaches the tick counter.
        check(counts.get("ticks", 0) <= counts.get("submissions", 0)
              <= counts.get("ticks", 0) + 1, f"{name}: every tick submitted")
        check(counts.get("presents", 0) + counts.get("suppressed", 0)
              == counts.get("submissions"),
              f"{name}: presents and suppressed cover the submissions")
        check(counts.get("irqs", 0) >= counts.get("ticks", 0),
              f"{name}: interrupts kept running")

    check(results["normal"][1].get("suppressed") == 0, "normal speed presents everything")
    check(results["ff-off"][1].get("suppressed") == 0, "the throttle is off by default")
    for name in ("ff-1.5x", "ff-4x", "ff-field"):
        counts = results[name][1]
        check(counts.get("suppressed", 0) > 0, f"{name}: the throttle engaged")
        check(counts.get("acquisitions", 0) <= counts.get("presents", 0) + 2,
              f"{name}: suppressed frames didn't acquire a swapchain")
    check(len(results["ff-shots"][2]) >= 10, "scheduled shots still landed")
    check(results["ff-shots"][2] == results["ff-shots-off"][2],
          "shot pixels match the unthrottled run frame for frame")
    check(results["ff-shots"][1].get("forced", 0) >= 10,
          "shot frames forced a full present")
    check(results["ff-pause"][1].get("forced", 0) > 0, "pause forced full frames")
    print(f"present_throttle_test: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
