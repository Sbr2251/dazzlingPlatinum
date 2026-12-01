#!/usr/bin/env python3
"""Lockstep determinism under load: run the same Gen 5 suite selection N times at once.

Each copy is a `gen5_suite.py -j 1` run with identical arguments, so every copy plays the same
cases in the same order in one game process. In headless lockstep the game must not depend on
wall-clock time or thread scheduling, so every case must end with the same outcome after exactly
the same number of frames in every copy, however loaded the machine is. Exit 1 on any difference.

It used to differ by a driver step (4 frames) in about one case in ten under load: the PXI
threads handled sound commands asynchronously, so a cry or sound effect started a frame or more
later when the machine was busy, and every wait on it (Sound_IsPokemonCryPlaying,
Sound_IsEffectPlaying) moved (fixed by SIM_Pxi_LockstepDrain in libntr sim7/src/pxi.c).

  python3 tools/dazzling/test/gen5_determinism.py --copies 4 -- --tier full --layers species,moves \\
      --species-limit 16 --move-limit 8
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--copies", type=int, default=4)
    ap.add_argument("--out", default="/tmp/dz/gen5-determinism")
    ap.add_argument("suite_args", nargs="*", help="arguments for gen5_suite.py (after --)")
    args = ap.parse_args(argv)
    suite_args = args.suite_args or ["--tier", "full", "--layers", "species,moves", "--species-limit", "16",
                                     "--move-limit", "8"]
    os.makedirs(args.out, exist_ok=True)
    procs = []
    for i in range(args.copies):
        out = os.path.join(args.out, f"copy{i}")
        log = open(os.path.join(args.out, f"copy{i}.log"), "w")
        procs.append((out, subprocess.Popen([sys.executable, os.path.join(HERE, "gen5_suite.py"), "-j", "1", "--out", out]
                                            + suite_args, stdout=log, stderr=subprocess.STDOUT)))
    runs = []
    for out, p in procs:
        p.wait()
        try:
            with open(os.path.join(out, "results.json")) as f:
                res = json.load(f)["results"]
        except (OSError, ValueError, KeyError) as e:
            print(f"{out}: no results ({e})")
            runs.append(None)
            continue
        runs.append({r["id"] + "@" + str(r.get("settings")): (r.get("outcome"), r.get("frames"))
                     for r in res if r.get("status") != "skip"})
    good = [r for r in runs if r is not None]
    if len(good) < 2:
        print("fewer than two copies produced results")
        return 2
    ids = sorted(set().union(*good))
    differ = 0
    for cid in ids:
        vals = [r.get(cid) for r in good]
        # a copy whose run broke off (suite_error: the game could not boot) is not a difference
        seen = {v for v in vals if v and v[0] not in ("suite_error", None)}
        if len(seen) > 1:
            differ += 1
            print(f"DIFF {cid}: {vals}")
    print(f"{len(ids)} cases x {len(good)} copies: {differ} differ")
    return 1 if differ or len(good) < len(runs) else 0


if __name__ == "__main__":
    sys.exit(main())
