#!/usr/bin/env python3
"""Paired real-simulator test for perf frame attribution.

The same two rendered frames have to report the same last-frame counters and
totals whether or not anyone queried perf between them, through either the
perf command or a state reply that embeds it. Late GPU passes and the audio
gauge both arrive after the frame commits, so a settle that only runs on a
query gives the queried run different numbers from the unqueried one.

Usage:
  LP_NUM_THREADS=2 python3 tools/dazzling/test/test_perf_attribution.py \
      --game build_linux_dev/main --work-root /tmp/dz-perf-attribution
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run as runner  # noqa: E402


def one_run(game, work_root, name, intermediate):
    with open(os.path.join(HERE, "scenarios", "perf_render_work.json"), encoding="utf-8") as f:
        scenario = json.load(f)
    client = runner.GameClient(game, work_root, name, env_extra=scenario["env"],
                               config_extra=scenario["config"],
                               prj_extra=scenario["config_prj"], isolate_sim_env=True)
    try:
        client.cmd({"cmd": "import_save",
                    "path": os.path.join(HERE, "fixtures", "fixture_field.sav")})
        waited = 0
        while not client.state().get("field_ready"):
            if waited >= 1200:
                raise AssertionError(f"{name}: the fixture never reached the field")
            client.cmd({"cmd": "step", "frames": 10})
            waited += 10
        # Well into Jubilife, where the frame has real GPU passes and the
        # music has active channels to misattribute.
        client.cmd({"cmd": "step", "frames": 130})
        client.cmd({"cmd": "step", "frames": 1})
        if intermediate == "perf":
            client.cmd({"cmd": "perf"})
        elif intermediate == "state_perf":
            reply = client.cmd({"cmd": "state", "perf": True})
            if "perf" not in reply:
                raise AssertionError(f"{name}: the state reply carried no perf object")
        client.cmd({"cmd": "step", "frames": 1})
        perf = client.cmd({"cmd": "perf"})["perf"]
        state = client.state()
        render = client.cmd({"cmd": "inspect", "what": "render"})["data"]
        # Frame times are the one part of the reply that may differ.
        perf.pop("cpu_frame_us", None)
        perf.pop("render_frame_us", None)
        return {"perf": perf, "state": state, "render": render}
    finally:
        client.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", required=True)
    ap.add_argument("--work-root", default="/tmp/dz-perf-attribution")
    args = ap.parse_args(argv)
    os.makedirs(args.work_root, exist_ok=True)
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        os.environ.setdefault("SDL_VIDEO_DRIVER", "offscreen")
    runs = {}
    for intermediate in ("none", "perf", "state_perf"):
        runs[intermediate] = one_run(args.game, args.work_root,
                                     f"attribution-{intermediate}", intermediate)
        perf = runs[intermediate]["perf"]
        print(f"{intermediate}: frame {runs[intermediate]['state'].get('frame')} "
              f"gpu {perf['gpu']['render_passes']}/{perf['gpu']['copy_passes']} passes, "
              f"audio {perf['audio']['active_channels']} channels, "
              f"device {runs[intermediate]['render'].get('gpu_driver')} "
              f"{runs[intermediate]['render'].get('gpu_device')}", flush=True)
    base = runs["none"]
    if base["perf"]["gpu"]["render_passes"] <= 0 or base["perf"]["audio"]["active_channels"] <= 0:
        print("FAIL: the measured frame has no GPU passes or audio channels to attribute")
        return 1
    ok = True
    for name, other in runs.items():
        if other != base:
            ok = False
            for part in base:
                if other[part] != base[part]:
                    print(f"FAIL: {name} {part} differs from the unqueried run:\n"
                          f"  none: {json.dumps(base[part], sort_keys=True)}\n"
                          f"  {name}: {json.dumps(other[part], sort_keys=True)}")
    print("perf attribution: identical with no query, a perf query and a state-with-perf query"
          if ok else "perf attribution: polling changed the reported frame")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
