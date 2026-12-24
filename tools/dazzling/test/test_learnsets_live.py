#!/usr/bin/env python3
"""Live learnset readers: default moves, the reminder UI and the tutor.

Usage: python3 tools/dazzling/test/test_learnsets_live.py [--game build_linux_dev/main]

Default moves come from the real archive, because the restored tails are the
point. The reminder then gets a synthetic 40-entry learnset in the run
directory's own wotbl2 copy: a level-100 second entry stops the default scan
early, which leaves an empty slot and a long reminder list behind it, so the
test can scroll to the last entry and teach it without the summary screen.
The tutor path teaches its one move through the same menu, and a save/reload
cycle proves existing moves still load.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
from test_narc_resident import member, parse_narc  # noqa: E402
import test_learnsets as authored  # noqa: E402
import test_reload_scripts as live  # noqa: E402

problems = live.problems
check = live.check


def script_member(cmd, var):
    """Entry 0 End, 1 reminder, 2 tutor, each wrapped the way the game wraps them."""
    def wrapped(*commands):
        body = bytearray()
        body += struct.pack("<5H", cmd["SCRCMD_FADESCREEN"], 6, 1, 0, 0)
        body += struct.pack("<H", cmd["SCRCMD_WAITFADESCREEN"])
        for c in commands:
            body += c
        body += struct.pack("<H", cmd["SCRCMD_RETURNTOFIELD"])
        body += struct.pack("<5H", cmd["SCRCMD_FADESCREEN"], 6, 1, 1, 0)
        body += struct.pack("<H", cmd["SCRCMD_WAITFADESCREEN"])
        body += struct.pack("<H", cmd["SCRCMD_END"])
        return bytes(body)

    bodies = [
        struct.pack("<H", cmd["SCRCMD_END"]),
        wrapped(struct.pack("<2H", cmd["SCRCMD_OPENMOVEREMINDERMENU"], 0),
                struct.pack("<2H", cmd["SCRCMD_CHECKLEARNEDREMINDERMOVE"], var)),
        wrapped(struct.pack("<3H", cmd["SCRCMD_OPENMOVETUTORMENU"], 0,
                                [x.strip() for x in open(os.path.join(ROOT, "generated/moves.txt")) if x.strip()].index("MOVE_TACKLE")),
                struct.pack("<2H", cmd["SCRCMD_CHECKLEARNEDTUTORMOVE"], var)),
    ]
    header = 4 * len(bodies) + 2
    offsets, at = [], header
    for body in bodies:
        offsets.append(at)
        at += len(body)
    out = bytearray()
    for i, target in enumerate(offsets):
        out += struct.pack("<i", target - i * 4 - 4)
    out += struct.pack("<H", 0xFD13)
    for body in bodies:
        out += body
    return bytes(out)


def learnset_member(entries):
    out = bytearray(b"WOT2") + struct.pack("<HH", 1, len(entries))
    for level, move in entries:
        out += struct.pack("<HH", level, move)
    return bytes(out)


def press(game, key, settle=30):
    game.cmd({"cmd": "press", "keys": [key], "frames": 3})
    game.cmd({"cmd": "step", "frames": settle})


def script_done(game, frames=3000):
    waited = 0
    while waited < frames:
        state = game.state()
        if state.get("field_ready"):
            return state
        # The fanfare text waits for a button, so keep offering one.
        game.cmd({"cmd": "press", "keys": ["A"], "frames": 3})
        game.cmd({"cmd": "step", "frames": 60})
        waited += 63
    return game.state()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev/main"))
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()
    build = os.path.dirname(os.path.abspath(args.game))
    cmd, var = live.script_commands(), live.var_id(build)
    work = tempfile.mkdtemp(prefix="learnsets-live-")
    run = live.make_run_dir(args.game, work)
    game = live.Game(run)
    try:
        game.cmd({"cmd": "import_save", "path": os.path.join(HERE, "fixtures/fixture_field.sav")})
        game.cmd({"cmd": "step", "frames": 900})
        for _ in range(8):
            if game.state().get("app") == "field":
                break
            press(game, "A", 290)
        live.wait_for(game, lambda s: s.get("app") == "field", "the field")
        game.cmd({"cmd": "warp", "map": "MAP_HEADER_TWINLEAF_TOWN", "x": 10, "z": 10, "dir": "DIR_SOUTH"})
        game.cmd({"cmd": "step", "frames": 600})
        live.wait_for(game, lambda s: s.get("field_ready"), "a ready field")

        # Real default moves, restored tails included, plus a form. Every
        # expectation comes from the species JSON through the same reader
        # rules test_learnsets.py models, so editing a learnset changes the
        # expectation with it and only a reader that disagrees can fail.
        source, move_names = authored.source_learnsets()
        by_name = dict(source)
        cases = [("SPECIES_MR_MIME", 100), ("SPECIES_MR_MIME", 49),
                 ("SPECIES_BEHEEYEM", 100), ("SPECIES_CHESNAUGHT", 100),
                 ("SPECIES_BANETTE", 7), ("SPECIES_ROTOM", 100)]
        for species, level in cases:
            game.cmd({"cmd": "set_party", "slot": 0, "species": species, "level": level})
            moves = game.state()["party"][0]["moves"]
            want = [move_names[m] for m in authored.default_moves(by_name[species], level)]
            want += ["MOVE_NONE"] * (4 - len(want))
            print(f"default {species} {level}: {moves}")
            check(moves == want, f"{species} at {level} knows {moves}, not its JSON defaults {want}")
        # Production readers, through archive_probe: the compiled level-up
        # cursor and reminder list for every learnset past the old cap,
        # plus Fletchinder's name and its canary.
        species_names = [line.strip() for line in open(os.path.join(ROOT, "generated/species.txt")) if line.strip()]
        def probe(**kw):
            return game.cmd({"cmd": "archive_probe", **kw})
        for sp, learnset in source:
            if not sp.startswith("SPECIES_") or len(learnset) <= 20:
                continue
            for lv in sorted({level for level, _move in learnset[20:]}):
                r = probe(action="levelup", species=species_names.index(sp), level=lv, form=0)
                check(r["learned"] == authored.level_up_moves(learnset, lv),
                      f"production level-up {sp} {lv}: {r}")
            r = probe(action="reminder", species=species_names.index(sp), level=100, form=0)
            check(r["moves"] == authored.reminder_moves(learnset, 100, []),
                  f"production reminder for {sp} doesn't match its JSON: {r}")
        print(f"production readers: {[sp for sp, x in source if sp.startswith('SPECIES_') and len(x) > 20]}")
        r = probe(action="species_name", species=species_names.index("SPECIES_FLETCHINDER"))
        check(r["raw"][10] == 0xFFFF and r["raw"][11:] == [0xBEEF, 0xBEEF] and len(r["full"]) == 12,
              f"Fletchinder fits its canary and stays whole as a String: {r}")
        check(r["saved"] == r["raw"][:11] and r["saved"][10] == 0xFFFF and r["has_nickname"] == 0
              and r["prefix_is_nickname"] != 0,
              f"the saved default is the longest correct prefix, and typing it counts as a nickname: {r}")

        # Synthetic learnset and scripts, installed before either archive is
        # touched again: the script archive through a reload, the learnset by
        # replacing the run copy and reloading is not possible for it, so the
        # synthetic member has to be there from a fresh process. Instead this
        # process keeps the real archive and the test restarts below.
        prime = game.cmd({"cmd": "reload_scripts"})
        archive = prime["script_archive"]
        scripts = open(os.path.join(run, live.SCRIPT_REL), "rb").read()
        open(os.path.join(run, live.SCRIPT_REL), "wb").write(
            live.rebuild_narc(scripts, {archive: script_member(cmd, var)}))
        check(game.cmd({"cmd": "reload_scripts"}).get("ok") is True, "the reminder scripts reload")
        game.close()

        # Fresh process with the synthetic learnset already in place.
        wotbl = open(os.path.join(run, "poketool/personal/wotbl2.narc"), "rb").read()
        species = [line.strip() for line in open(os.path.join(ROOT, "generated/species.txt")) if line.strip()]
        entries = [(1, 1), (100, 2)] + [(1, move) for move in range(3, 41)]
        open(os.path.join(run, "poketool/personal/wotbl2.narc"), "wb").write(
            live.rebuild_narc(wotbl, {
                species.index("SPECIES_MR_MIME"): learnset_member(entries),
                species.index("SPECIES_BEHEEYEM"): learnset_member([(1, m) for m in range(1, 255)]),
                species.index("SPECIES_CHESNAUGHT"): learnset_member([(1, m) for m in range(1, 61)]),
                [name for name, _x in source].index("ICON_ROTOM_HEAT"): learnset_member([(7, 315)]),  # Rotom Heat, a nonzero form
            }))
        game = live.Game(run)
        game.cmd({"cmd": "import_save", "path": os.path.join(HERE, "fixtures/fixture_field.sav")})
        game.cmd({"cmd": "step", "frames": 900})
        for _ in range(8):
            if game.state().get("app") == "field":
                break
            press(game, "A", 290)
        live.wait_for(game, lambda s: s.get("app") == "field", "the field again")
        game.cmd({"cmd": "warp", "map": "MAP_HEADER_TWINLEAF_TOWN", "x": 10, "z": 10, "dir": "DIR_SOUTH"})
        game.cmd({"cmd": "step", "frames": 600})
        live.wait_for(game, lambda s: s.get("field_ready"), "a ready field again")
        game.cmd({"cmd": "set_party", "slot": 0, "species": "SPECIES_MR_MIME", "level": 50})
        moves = game.state()["party"][0]["moves"]
        print(f"synthetic default: {moves}")
        check(moves[1] == "MOVE_NONE", "the default scan stopped at the level-100 entry")
        def probe2(**kw):
            return game.cmd({"cmd": "archive_probe", **kw})
        r = probe2(action="reminder", species=species.index("SPECIES_BEHEEYEM"), level=100, form=0)
        check(len(r["moves"]) == 254 and r["terminator"] == 0xFFFF, f"254 reminder rows plus terminator: {len(r['moves'])}")
        r = probe2(action="inherit", species=species.index("SPECIES_CHESNAUGHT"), level=1, form=0, move=56)
        check(56 in r["moves"], f"actual inheritance past index 50: {r}")
        r = probe2(action="levelup", species=species.index("SPECIES_ROTOM"), level=7, form=1)
        check(r["learned"] == [315], f"nonzero form level-up: {r}")

        # Reminder: open, cancel out, reopen, scroll to the last entry, teach it.
        for attempt, keys in (("cancel", ["B"]), ("teach", ["DOWN"] * 37)):
            game.cmd({"cmd": "run_script", "id": 2})
            game.cmd({"cmd": "step", "frames": 120})
            game.cmd({"cmd": "archive_probe", "action": "heap_poison"})
            game.cmd({"cmd": "step", "frames": 480})
            for key in keys:
                press(game, key, 12)
            game.cmd({"cmd": "step", "frames": 360})  # let any prompt text finish
            game.cmd({"cmd": "screenshot", "path": os.path.join(work, f"reminder-{attempt}.bmp")})
            press(game, "A", 360)   # select, or answer the give-up prompt
            if attempt == "teach":
                press(game, "A", 600)  # yes, teach it
            state = script_done(game)
            print(f"reminder {attempt}: party={state.get('party')} vars={state.get('vars')}")
            check(state.get("field_ready") is True, f"the reminder {attempt} returned to the field")
        moves = game.state()["party"][0]["moves"]
        move_names = [line.strip() for line in open(os.path.join(ROOT, "generated/moves.txt")) if line.strip()]
        print(f"after reminder: {moves} (last entry was {move_names[40]})")
        check(move_names[40] in moves, "the last reminder entry was taught")

        # Tutor: one move through the same menu.
        game.cmd({"cmd": "run_script", "id": 3})
        game.cmd({"cmd": "step", "frames": 120})
        game.cmd({"cmd": "archive_probe", "action": "heap_poison"})
        game.cmd({"cmd": "step", "frames": 480})
        game.cmd({"cmd": "screenshot", "path": os.path.join(work, "tutor.bmp")})
        press(game, "A", 360)
        press(game, "A", 600)
        state = script_done(game)
        moves = game.state()["party"][0]["moves"]
        print(f"after tutor: {moves}")
        check("MOVE_TACKLE" in moves, "the one-move tutor path still teaches")

        # Existing moves survive a save and a fresh process.
        game.cmd({"cmd": "save"})
        game.cmd({"cmd": "step", "frames": 300})
        before = game.state()["party"][0]["moves"]
        game.close()
        game = live.Game(run)
        game.cmd({"cmd": "step", "frames": 900})
        for _ in range(10):
            if game.state().get("app") == "field":
                break
            press(game, "A", 290)
        after = game.state()["party"][0]["moves"]
        check(after == before, f"saved moves reload as {after}, not {before}")
    finally:
        game.close()
        print(f"screenshots and run dir at {run}" if (args.keep or problems) else "")
        if not args.keep and not problems:
            shutil.rmtree(work, ignore_errors=True)
    print(f"learnsets live test: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
