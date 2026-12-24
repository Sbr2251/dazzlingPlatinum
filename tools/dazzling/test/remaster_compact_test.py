#!/usr/bin/env python3
"""Compact remaster attachments have to produce the legacy picture exactly.

Usage: python3 tools/dazzling/test/remaster_compact_test.py [build-dir] [-j N]

Each scene renders twice through the SDL GPU backend, once with
SIM_FX_REMASTER_COMPACT=1 and once with =0, and the screenshots must match
byte for byte. The log lines also prove which set really got allocated, so
an identical pair can't pass by compact mode never engaging. Software
Vulkan makes this slow, which is why the internal scale stays at 2 and the
games run in parallel.
"""
import concurrent.futures
import hashlib
import os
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
]


def render(job):
    tmp, name, env, steps, compact = job
    label = f"remaster-{name}-{compact}"
    e = {"SIM_RENDERER": "gpu", "SIM_FX_REMASTER": "1",
         "SIM_FX_REMASTER_LOG": "1", "SIM_FX_REMASTER_COMPACT": compact}
    e.update(env)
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
        shot = os.path.join(tmp, label + ".bmp")
        client.cmd({"cmd": "screenshot", "path": shot})
        logs = [l for l in open(client.stderr_path).read().splitlines()
                if "fx_remaster:" in l]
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
        jobs = [(tmp, name, env, steps, c)
                for name, env, steps in SCENES for c in ("1", "0")]
        with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as pool:
            results = list(pool.map(render, jobs))
    by = {(name, c): (digest, logs) for name, c, digest, logs in results}
    for name, _, _ in SCENES:
        compact, legacy = by[(name, "1")], by[(name, "0")]
        engaged = any("compact=1" in l and "colour=512x384" in l
                      and "depth=512x384" in l for l in compact[1]) or \
            any("compact=1" in l for l in compact[1])
        stacked = any("compact=0" in l for l in legacy[1])
        same = compact[0] == legacy[0]
        print(f"{name:10} compact {compact[0]} legacy {legacy[0]} "
              f"{'identical' if same else 'DIFFER'}")
        for log in compact[1] + legacy[1]:
            print(f"           {log}")
        if not (same and engaged and stacked):
            failures += 1
    print(f"remaster_compact_test: {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
