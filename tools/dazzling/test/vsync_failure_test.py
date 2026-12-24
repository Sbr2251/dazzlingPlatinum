#!/usr/bin/env python3
"""A GL driver that can't enable vsync must not take the frame cap with it.

Usage: python3 tools/dazzling/test/vsync_failure_test.py [build-dir]

Windows SDL explicitly allows unsupported WGL swap control, and no display
here reproduces that, so a preload shim owns the swap interval: it reports a
synthetic refresh, fails the setter for as long as the run asks, and counts
the pacer's nanosleeps and the swaps they precede. The display policy still
chooses the interval; what the test pins is the separate fallback, namely
that a capped game keeps its deadline while swaps are free, gives the
deadline back when vsync recovers, and never invents a cap the player
turned off.
"""
import concurrent.futures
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
#include <time.h>
#include <unistd.h>
#include <sys/syscall.h>
static long swaps, sleeps, sets, sleeps_at_80, sleeps_at_160;
static int actual;
static long swap_tid;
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
bool SDL_GL_SetSwapInterval(int interval) {
    sets++;
    const char *e = getenv("SIM_TEST_VSYNC_FAIL_UNTIL");
    long until = e ? atol(e) : 0;      /* -1 fails for the whole run */
    if (interval != 0 && (until < 0 || swaps < until)) {
        actual = 0;
        return false;                   /* unsupported WGL swap control */
    }
    actual = interval;
    return true;
}
bool SDL_GL_GetSwapInterval(int *interval) {
    if (interval) *interval = actual;
    return true;
}
typedef int (*SleepFn)(const struct timespec *, struct timespec *);
int nanosleep(const struct timespec *req, struct timespec *rem) {
    /* The swapping thread only: it has no other reason to nanosleep, since
       audio and the workers sleep on their own threads. */
    if (req && swap_tid && syscall(SYS_gettid) == swap_tid) sleeps++;
    return ((SleepFn)dlsym(RTLD_NEXT, "nanosleep"))(req, rem);
}
typedef bool (*SwapFn)(SDL_Window *);
bool SDL_GL_SwapWindow(SDL_Window *w) {
    swap_tid = syscall(SYS_gettid);
    swaps++;
    if (swaps == 80) sleeps_at_80 = sleeps;
    if (swaps == 160) sleeps_at_160 = sleeps;
    const char *path = getenv("SIM_TEST_PACE_LOG");
    if (path) {
        FILE *f = fopen(path, "w");   /* the debug exit is _exit */
        if (f) {
            fprintf(f, "swaps=%ld sleeps=%ld sets=%ld sleeps_at_80=%ld "
                       "sleeps_at_160=%ld\n",
                    swaps, sleeps, sets, sleeps_at_80, sleeps_at_160);
            fclose(f);
        }
    }
    return ((SwapFn)dlsym(RTLD_NEXT, "SDL_GL_SwapWindow"))(w);
}
"""

RUNS = {
    # name: (env, config, control)
    "failed-60": ({"SIM_TEST_REFRESH_MILLIHZ": "60000",
                   "SIM_TEST_VSYNC_FAIL_UNTIL": "-1"}, {}, False),
    "failed-5994": ({"SIM_TEST_REFRESH_MILLIHZ": "59940",
                     "SIM_TEST_VSYNC_FAIL_UNTIL": "-1"}, {}, False),
    "failed-unknown": ({"SIM_TEST_REFRESH_MILLIHZ": "0",
                        "SIM_TEST_VSYNC_FAIL_UNTIL": "-1"}, {}, False),
    "working-60": ({"SIM_TEST_REFRESH_MILLIHZ": "60000"}, {}, False),
    "recovery": ({"SIM_TEST_REFRESH_MILLIHZ": "60000",
                  "SIM_TEST_VSYNC_FAIL_UNTIL": "80"}, {}, False),
    "failed-cap-off": ({"SIM_TEST_REFRESH_MILLIHZ": "60000",
                        "SIM_TEST_VSYNC_FAIL_UNTIL": "-1"},
                       {"CapFrameRate": "false"}, False),
    "control": ({"SIM_TEST_REFRESH_MILLIHZ": "60000",
                 "SIM_TEST_VSYNC_FAIL_UNTIL": "-1"}, {}, True),
}


def render(job):
    tmp, name, extra, config, control, shim = job
    work = os.path.join(tmp, "work")
    os.makedirs(work, exist_ok=True)
    config = dict(config, InternalResolutionScale="1", VsyncInterval="1")
    log = os.path.join(tmp, name + ".log")
    if control:
        env = {"SIM_RENDERER": "gl", "LD_PRELOAD": shim,
               "SIM_TEST_PACE_LOG": log}
        env.update(extra)
        client = runner.GameClient(f"{BUILD}/main", work, name, env_extra=env,
                                   config_extra=config)
        try:
            client.cmd({"cmd": "step", "frames": 240})
            state = client.cmd({"cmd": "state"})
        finally:
            try:
                client.cmd({"cmd": "quit"})
            except Exception:
                client.proc.kill()
        counts = {}
        if os.path.exists(log):
            counts = {k: int(v) for k, v in
                      re.findall(r"(\w+)=(-?\d+)", open(log).read())}
        counts["frame"] = int(state.get("frame", 0))
        return name, counts, 0
    run_dir, argv = runner.make_run_dir(f"{BUILD}/main", work, name,
                                        config_extra=config)
    env = dict(os.environ)
    env.update({"SDL_VIDEO_DRIVER": "offscreen", "SDL_AUDIO_DRIVER": "dummy",
                "LP_NUM_THREADS": "2", "SIM_RENDERER": "gl",
                "LD_PRELOAD": shim, "SIM_DEBUG_EXIT_FRAME": "240",
                "SIM_FIXED_RTC": "2026-01-01T12:00:00", "SIM_SEED": "12345",
                "SIM_TEST_PACE_LOG": log})
    env.update(extra)
    for key in ("SIM_HEADLESS", "SIM_CONTROL"):
        env.pop(key, None)
    proc = subprocess.run(argv, cwd=run_dir, env=env, capture_output=True,
                          text=True, timeout=900)
    counts = {}
    if os.path.exists(log):
        counts = {k: int(v) for k, v in
                  re.findall(r"(\w+)=(-?\d+)", open(log).read())}
    return name, counts, proc.returncode


def main():
    os.chdir(ROOT)
    failures = []

    def check(ok, what):
        print(f"{'ok  ' if ok else 'FAIL'} {what}")
        if not ok:
            failures.append(what)

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "pace.c")
        shim = os.path.join(tmp, "pace.so")
        open(src, "w").write(SHIM)
        subprocess.run(["gcc", "-shared", "-fPIC", "-w", src, "-ldl", "-o", shim],
                       check=True, env=os.environ)
        jobs = [(tmp, n, e, c, ctl, shim) for n, (e, c, ctl) in RUNS.items()]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = {r[0]: r for r in pool.map(render, jobs)}

    for name, (_, counts, rc) in results.items():
        print(f"{name:15} {counts}")
        check(rc == 0, f"{name} exited cleanly")
    failed = results["failed-60"][1]
    check(failed.get("swaps", 0) > 200, "the failed run really swapped")
    check(failed.get("sets", 0) > 200, "the driver kept refusing the interval")
    for name in ("failed-60", "failed-5994", "failed-unknown"):
        counts = results[name][1]
        # Software GL overruns the frame budget more often than not, so
        # the signal is dozens of pacer sleeps against exactly none.
        check(counts.get("sleeps", 0) > counts.get("swaps", 1) // 6,
              f"{name}: the capped deadline held the speed")
    check(results["working-60"][1].get("sleeps", 1) == 0,
          "working vsync at 60 Hz stays the sole pacer")
    rec = results["recovery"][1]
    check(rec.get("sleeps_at_80", 0) > 10,
          "the deadline paced the run while vsync was broken")
    check(rec.get("sleeps", 0) - rec.get("sleeps_at_160", 0) == 0,
          "recovery handed pacing back to vsync")
    check(results["failed-cap-off"][1].get("sleeps", 1) == 0,
          "cap off gets no deadline from a failed setter")
    check(results["control"][1].get("frame", 0) >= 240,
          "control granted every frame it was asked for")
    check(results["control"][1].get("sleeps", 1) == 0,
          "control never paced")
    print(f"vsync_failure_test: {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
