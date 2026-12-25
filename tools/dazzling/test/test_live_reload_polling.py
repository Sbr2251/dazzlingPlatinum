#!/usr/bin/env python3
"""Live reload polling in a real (non-lockstep) run.

Usage: python3 tools/dazzling/test/test_live_reload_polling.py [--game build_linux_dev/main]

Lockstep always forces a reload and never polls, so it can't see the
mistakes polling makes. This test boots the game the way live.py run does,
on private copies, and checks the three that matter: boot says nothing,
a good edit beside a broken file still shows once the broken file is
repaired, and a missing archive is reported once rather than every second.
"""
import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import test_live_reload as T  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev/main"))
    args = parser.parse_args()
    work = tempfile.mkdtemp(prefix="live-polling-")
    run = T.make_run_dir(os.path.abspath(args.game), work)
    save = os.path.join(work, "s.bin")
    shutil.copy(os.path.join(HERE, "fixtures/fixture_field.sav"), save)
    env = dict(os.environ, SIM_LIVE_RELOAD="1", SIM_SAVE_PATH=save,
               SIM_DEBUG_FAST="1", SIM_BOOT_DIRECT_SAVE="1",
               SIM_DEBUG_KEYS="400:A,700:A,1000:A,1300:A",
               SIM_LIVE_WARP="MAP_HEADER_TWINLEAF_TOWN:111,868")
    env.pop("SIM_CONTROL", None)
    env.setdefault("SIM_RENDERER", "gl")
    log = open(os.path.join(work, "log"), "w")
    proc = subprocess.Popen([os.path.join(run, "main")], cwd=run, env=env,
                            stdout=log, stderr=log)
    status_path = os.path.join(run, ".live_reload_status.json")

    def lines():
        return [l.strip() for l in open(os.path.join(work, "log"), errors="replace")
                if l.startswith("[live]")]

    def status():
        try:
            return json.load(open(status_path))
        except Exception:
            return None

    def wait(cond, timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            s = status()
            if s and cond(s):
                return s
            if proc.poll() is not None:
                break
            time.sleep(0.1)
        return status()

    def put(rel, data):
        tmp = os.path.join(run, rel) + ".tmp"
        open(tmp, "wb").write(data)
        os.replace(tmp, os.path.join(run, rel))

    try:
        s = wait(lambda s: s.get("sequence", 0) >= 1, timeout=180)
        T.check(bool(s) and s.get("map") == "MAP_HEADER_TWINLEAF_TOWN",
                "the game booted and adopted its loose files: %s" % (s and s.get("message")))
        time.sleep(3)
        T.check(lines() == [], "boot with live reload on says nothing (got %s)" % lines())

        # A valid land edit beside a truncated area_data, with no token.
        land = open(os.path.join(run, T.LAND), "rb").read()
        area = open(os.path.join(run, T.AREA), "rb").read()
        data, origin, spans = T.parse_narc_bytes(land)
        members = [T.member(data, origin, spans, i) for i in range(len(spans))]
        target = next(i for i in status()["ids"]["land_ids"]
                      if i not in (0xFFFF,) and len(members[i]) > 16)
        members[target] = T.edit_height(members[target])
        seq = status()["sequence"]
        put(T.AREA, area[:len(area) // 2])
        put(T.LAND, T.write_narc(members))
        s = wait(lambda s: s["sequence"] > seq and s["status"] == "refused")
        T.check(bool(s) and s["status"] == "refused",
                "the mixed generation refuses whole: %s" % (s and s["message"]))
        time.sleep(2.5)
        T.check(len(lines()) == 1, "and it says so once (got %s)" % lines())

        seq = status()["sequence"]
        put(T.AREA, area)  # repair only the broken file
        s = wait(lambda s: s["sequence"] > seq and s["status"] == "done", timeout=20)
        land_row = [a for a in s["archives"] if a["name"] == "land_data"][0] if s else {}
        T.check(bool(s) and land_row.get("changed") and "heights" in s["changed"],
                "the good edit shows once the broken file is repaired: %s"
                % (s and s["message"]))

        # A missing archive, for long enough that a per-second toast shows.
        before = len(lines())
        hold = os.path.join(run, T.LIGHT)
        os.rename(hold, hold + ".gone")
        time.sleep(6)
        said = lines()[before:]
        T.check(len(said) == 1 and "missing" in said[0],
                "a missing archive is reported once in six seconds (got %s)" % said)
        seq = status()["sequence"]
        os.rename(hold + ".gone", hold)
        s = wait(lambda s: s["sequence"] > seq, timeout=20)
        T.check(bool(s) and s["status"] == "done",
                "and polling notices when it comes back: %s" % (s and s["message"]))
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except Exception:
            proc.kill()
        shutil.rmtree(work, ignore_errors=True)
    print("%d problems" % len(T.problems))
    return 1 if T.problems else 0


if __name__ == "__main__":
    sys.exit(main())
