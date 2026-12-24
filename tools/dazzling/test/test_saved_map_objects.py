#!/usr/bin/env python3
"""Save-capacity test: 63, 64 and 65 eligible map objects, plus excluded ones.

Drives a headless build through the real save paths. The boundary cases run
on the fixture save's map with invisible debug objects on top; border clones
carry the real status flag and an invisible object carries the
follower local id (the follower archive is not in every build), so the
predicate under test is the production one. A refused save has to leave the object
snapshot, the Underground entry behind it and the file itself exactly as
they were, and the late write that a snapshot-first path would make has to
fail too. Finally the test saves in Jubilife City, the densest authored map,
when that story save is available.

Usage:
    python3 tools/dazzling/test/test_saved_map_objects.py --build build_linux_dev
        [--out DIR] [--jubilife-save PATH]
"""
import argparse
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from repro_lib import ReproSession, TITLE_STEPS  # noqa: E402

JUBILIFE = "~/Downloads/dazzling_platinum_test_saves_v2/raw_sav/A1-04_jubilife_before_rally.sav"
COMMON_SAVE_SCRIPT = 2005  # CommonScript_SaveAndStoreResult


def check(cond, message):
    print(("ok   " if cond else "FAIL ") + message)
    if not cond:
        raise SystemExit(1)


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def session(build, out, save=None):
    return ReproSession(build_dir=build, save=save, layout=None, renderer="gl",
                        cine=False, resolution_scale=1, out_dir=out,
                        extra_env={"LP_NUM_THREADS": "2", "SIM_WATCHDOG_SEC": "0"})


def state(s):
    r = s.cmd({"cmd": "save_objects_state"})
    check(r.get("ok"), f"save_objects_state replies: {r}")
    return r


def spawn_to(s, target, clones=3):
    s.cmd({"cmd": "clear_spawned_map_objects"})
    base = state(s)["eligible"]
    r = s.cmd({"cmd": "spawn_map_objects", "eligible": target - base, "border_clones": clones, "follower": 1})
    check(r.get("eligible") == target,
          f"{target} eligible objects with {clones} border clones and a follower present (base {base}, got {r.get('eligible')})")
    return r


def save_error_message(s, out, script=COMMON_SAVE_SCRIPT):
    """Run the menu's save script and collect the text the player is shown."""
    r = s.cmd({"cmd": "run_script", "id": script})
    check(r.get("ok"), f"save script starts: {r}")
    seen = []
    for _ in range(400):
        s.step(10)
        st = s.state()
        ir = s.cmd({"cmd": "inspect", "what": "text"})
        txt = ((ir.get("data") or {}).get("text") or "").strip() if ir.get("ok") else ""
        if txt and txt not in seen:
            seen.append(txt)
            if "Save error" in txt and out:
                s.screenshot(os.path.join(out, "save_refused"))
        if st.get("script") is None and seen:
            break
        if st.get("message_waiting") or txt:
            s.press(["A"], frames=6)
    return seen


def reboot(s):
    s.cmd({"cmd": "import_save", "path": os.path.join(s.run_dir, "save.bin")})
    for step in TITLE_STEPS:
        if "press" in step:
            s.press([step["press"]], frames=step.get("frames", 1))
        else:
            s.step(step["step"])
    for _ in range(120):
        st = s.state()
        if st.get("app") == "field" and st.get("player"):
            break
        s.press(["B"], frames=10)
        s.step(50)
    return s.settle(frames=2400)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--jubilife-save", default=os.path.expanduser(JUBILIFE))
    args = ap.parse_args()

    with session(args.build, args.out) as s:
        st = s.boot_to_field()
        save_path = os.path.join(s.run_dir, "save.bin")
        print(f"field: {st.get('map')} player={st.get('player')}")
        s.cmd({"cmd": "set_follower", "enabled": True})
        s.step(120)
        print(f"follower: {s.cmd({'cmd': 'follower_state'})}")
        print(f"base: {state(s)}")

        for target in (63, 64):
            spawn_to(s, target)
            r = s.cmd({"cmd": "save"})
            after = state(s)
            check(r.get("ok") is True, f"save with {target} eligible objects succeeds: {r}")
            check(after["snapshot_occupied"] == target and not after["refused"],
                  f"snapshot holds {target} objects and the latch is clear: {after}")

        before = state(s)
        before_file = file_hash(save_path)
        spawn_to(s, 65)
        r = s.cmd({"cmd": "save"})
        after = state(s)
        check(r.get("ok") is False and "too many map objects" in (r.get("error") or ""),
              f"save with 65 eligible objects is refused out loud: {r}")
        check(after["refused"] and after["snapshot_hash"] == before["snapshot_hash"]
              and after["underground_hash"] == before["underground_hash"],
              "snapshot and Underground canaries are untouched")
        check(file_hash(save_path) == before_file, "save file is byte-identical after the refusal")

        r = s.cmd({"cmd": "write_save"})
        check(r.get("ok") is False and file_hash(save_path) == before_file,
              f"a later write without a fresh snapshot cannot publish the stale state: {r}")
        r = s.cmd({"cmd": "snapshot_field"})
        check(r.get("ok") is False, f"the snapshot-first path refuses too: {r}")
        r = s.cmd({"cmd": "write_save"})
        check(r.get("ok") is False and file_hash(save_path) == before_file,
              "and its late write still cannot reach the file")

        seen = save_error_message(s, args.out)
        print(f"player saw: {seen}")
        check(any("Save error" in t for t in seen), "the player is shown the save error")
        check(file_hash(save_path) == before_file, "the scripted save left the file alone as well")

        # Script 2006 requests the extra pages. Its first in-range retry
        # used to clear that request while the old latch skipped the work.
        s.cmd({"cmd": "clear_extra_save_initialized"})
        seen = save_error_message(s, args.out, script=2006)
        print(f"2006 refusal: {seen} {state(s)}")
        check(any("Save error" in t for t in seen) and not state(s)["extra_initialized"],
              "script 2006 refuses without initializing extra pages")
        spawn_to(s, 64)
        seen = save_error_message(s, args.out, script=2006)
        print(f"2006 retry: {seen} {state(s)}")
        check(state(s)["extra_initialized"], "the first retry initializes the extra pages")
        r = s.cmd({"cmd": "save"})
        check(r.get("ok") is True and not state(s)["refused"],
              f"retry at exactly 64 succeeds and clears the latch: {r}")
        retried_file = file_hash(save_path)
        st = reboot(s)
        after = state(s)
        print(f"after reload: {st.get('map')} {after}")
        check(st.get("app") == "field" and not after["refused"] and after["extra_initialized"],
              "the retried save reloads with extra pages initialized")
        check(file_hash(save_path) == retried_file, "reload does not rewrite the save")

    if os.path.exists(args.jubilife_save):
        with session(args.build, args.out, save=args.jubilife_save) as s:
            st = s.boot_to_field()
            print(f"jubilife: {st.get('map')} player={st.get('player')} {state(s)}")
            check("JUBILIFE" in (st.get("map") or ""), "the busiest-map save really is Jubilife")
            r = s.cmd({"cmd": "save"})
            after = state(s)
            check(r.get("ok") is True and not after["refused"],
                  f"an ordinary save in Jubilife works ({after['eligible']} eligible objects): {r}")
            st = reboot(s)
            check("JUBILIFE" in (st.get("map") or ""), "and it reloads in Jubilife")
    else:
        print(f"skip Jubilife: {args.jubilife_save} is not here")
    print("saved map objects: all checks passed")


if __name__ == "__main__":
    main()
