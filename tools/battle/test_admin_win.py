#!/usr/bin/env python3
"""Admin "Win Current Battle" checks.

The static half needs no build and runs from static_checks.py. It guards the
invariants that make the win safe rather than a memory poke: the request
lives on the per-battle context, network and playback battles refuse it,
the server only consumes it at states where no script or menu owns the
screen, and the result comes from the ordinary victory path.

The live half drives a built game through the headless protocol:

  python3 tools/battle/test_admin_win.py --build-dir build_macos

It asks for a win during a trainer double battle's encounter, at a wild
battle's command menu, and after choosing a move, then checks that each
battle records BATTLE_RESULT_WIN, returns to the field, and leaves no
request behind for the next one.
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BATTLE_RESULT_WIN = 1 << 0


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def function_body(source, name):
    """The body of a C function definition, matched by braces."""
    m = re.search(r"^[\w \*]*\b%s\([^)]*\)\s*\{" % re.escape(name), source, re.M)
    if not m:
        raise AssertionError("no definition of %s" % name)
    depth, i = 1, m.end()
    while depth:
        depth += {"{": 1, "}": -1}.get(source[i], 0)
        i += 1
    return source[m.end():i - 1]


def strip_comments(source):
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)


def static_checks():
    errs = []

    def check(cond, msg):
        if not cond:
            errs.append(msg)

    controller = read("src/battle/battle_controller_player.c")
    context = read("include/battle/battle_context.h")
    script = read("res/battle/scripts/subscripts/subscript_admin_win.s")
    gui = read("src/port/sim_gui_prj.cpp")

    # The request is per-battle state, cleared with the context and freed with
    # it. A file-scope flag in the GUI or the debug wrapper would survive a
    # battle that ended on its own and win the next one unasked.
    check("u8 adminWinRequested;" in context,
          "adminWinRequested is not on BattleContext")
    for rel in ("src/port/sim_gui_prj.cpp", "src/port/debug_field.c"):
        check(not re.search(r"static[^;]*\b\w*(?:[Ww]in)\w*\s*(?:=|;)", strip_comments(read(rel))),
              "%s keeps win state of its own" % rel)

    # Who may be beaten this way.
    status = strip_comments(function_body(controller, "BattleAdminWin_GetStatus"))
    for token, why in (
        ("BATTLE_TYPE_LINK", "network battles"),
        ("BATTLE_STATUS_RECORDING", "Vs. Recorder playbacks"),
        ("BATTLE_TYPE_SAFARI", "Safari encounters"),
        ("BATTLE_TYPE_PAL_PARK", "Pal Park encounters"),
        ("BATTLE_TYPE_CATCH_TUTORIAL", "the catch tutorial"),
        ("BattleSystem_IsInitialized", "a battle that has not initialized"),
        ("battleEndFlag", "a battle that already ended"),
        ("BATTLE_IN_PROGRESS", "a battle with a result"),
    ):
        check(token in status, "BattleAdminWin_GetStatus does not refuse %s" % why)

    # Where the server may take it. Command selection and script execution
    # are the two that matter: a menu task or a script Call owns the screen
    # in both, and RESULT onward means the ending is already running.
    boundary = strip_comments(function_body(controller, "BattleAdminWin_AtSafeBoundary"))
    states = set(re.findall(r"case (BATTLE_CONTROL_\w+):", boundary))
    expected = {
        "BATTLE_CONTROL_INIT_COMMAND_SELECTION",
        "BATTLE_CONTROL_CALC_TURN_ORDER",
        "BATTLE_CONTROL_BRANCH_ACTIONS",
        "BATTLE_CONTROL_CHECK_FIELD_CONDITIONS",
        "BATTLE_CONTROL_CHECK_MON_CONDITIONS",
        "BATTLE_CONTROL_CHECK_SIDE_CONDITIONS",
        "BATTLE_CONTROL_TURN_END",
    }
    check(states == expected,
          "safe boundaries are %s, not %s" % (sorted(states), sorted(expected)))
    for token, why in (
        ("taskData == NULL", "a capture or EXP task"),
        ("scriptStackPointer == 0", "a script Call left on the stack"),
        ("SYSCTL_MON_FAINTED", "a queued faint"),
        ("SYSCTL_PAYOUT_EXP", "a queued EXP payout"),
        ("BattleAdminWin_PlayerMenuOutstanding", "an outstanding player menu"),
    ):
        check(token in boundary, "the boundary check does not wait for %s" % why)

    menus = strip_comments(function_body(controller, "BattleAdminWin_PlayerMenuOutstanding"))
    for command in ("SET_COMMAND_SELECTION", "SHOW_MOVE_SELECT_MENU", "SHOW_TARGET_SELECT_MENU",
                    "SHOW_BAG_MENU", "SHOW_PARTY_MENU", "SHOW_YES_NO_MENU", "FORGET_MOVE"):
        check("BATTLE_COMMAND_" + command in menus,
              "the outstanding-menu check misses BATTLE_COMMAND_%s" % command)

    # Consuming the request starts a script. It does not write a result, HP
    # or a faint itself, which is what would skip the ordinary ending.
    consume = strip_comments(function_body(controller, "BattleAdminWin_TryConsume"))
    check("LOAD_SUBSEQ(subscript_admin_win)" in consume,
          "the request does not load subscript_admin_win")
    check("BATTLE_CONTROL_EXEC_SCRIPT" in consume and "BATTLE_CONTROL_RESULT" in consume,
          "the admin script does not hand over to the result state")
    for poke in ("SetResultMask", "resultMask =", "curHP =", "SYSCTL_MON_FAINTED_SHIFT",
                 "battleEndFlag = TRUE"):
        check(poke not in consume, "consuming the request pokes %s" % poke)
    check(consume.count("adminWinRequested = FALSE") == 2,
          "the request is not cleared both when it lands and when the battle ends first")
    check("BattleAdminWin_TryConsume(battleSys, battleCtx);" in
          strip_comments(function_body(controller, "BattleContext_Main")),
          "BattleContext_Main does not consume the request")

    # The script recalls a trainer's Pokemon, then records the win last, as
    # FLAG_ON: BTLVAR_RESULT_MASK addresses a u8 through an int *, so a SET
    # would clear the fields after it.
    code = [ln.strip() for ln in strip_comments(script).splitlines() if ln.strip()]
    check("UpdateVar OPCODE_FLAG_ON, BTLVAR_RESULT_MASK, BATTLE_RESULT_WIN" in code,
          "the subscript does not record BATTLE_RESULT_WIN with FLAG_ON")
    check(not any("OPCODE_SET, BTLVAR_RESULT_MASK" in ln for ln in code),
          "the subscript SETs the result mask over its neighbouring fields")
    if any("BATTLE_RESULT_WIN" in ln for ln in code):
        win = next(i for i, ln in enumerate(code) if "BATTLE_RESULT_WIN" in ln)
        check(all(i < win for i, ln in enumerate(code) if ln.startswith("RecallPokemon")),
              "the subscript recalls Pokemon after recording the win")
        check(code[win + 1:] == ["End"], "the subscript does work after recording the win")
    for token in ("RecallPokemon BTLSCR_ENEMY_SLOT_1", "RecallPokemon BTLSCR_ENEMY_SLOT_2",
                  "HealthBoxSlideOut BTLSCR_ENEMY", "BATTLE_TYPE_TRAINER", "BATTLE_TYPE_DOUBLES"):
        check(any(token in ln for ln in code), "the subscript misses %s" % token)

    # The three subscript registries have to agree entry for entry, or a
    # script index means different things to the NARC and to the compiler.
    order = read("res/battle/scripts/subscripts/sub_seq.order").split()
    generated = read("generated/battle_subscripts.txt").split()
    meson = re.findall(r"'(subscript_\w+)\.s'", read("res/battle/scripts/subscripts/meson.build"))
    check(order[-1] == "subscript_admin_win",
          "subscript_admin_win is not appended, so it shifts existing script indexes")
    check(generated == ["BATTLE_" + name.upper() for name in order],
          "generated/battle_subscripts.txt disagrees with sub_seq.order")
    check(sorted(meson) == sorted(order),
          "the subscripts meson list disagrees with sub_seq.order")

    # Menus close through their own paths, and the prompts that are real
    # decisions stay the player's.
    display = read("src/battle/battle_display.c")
    bag = read("src/battle_sub_menus/battle_bag.c")
    party = read("src/battle_sub_menus/battle_party.c")
    check(display.count("BattleAdminWin_IsPending") >= 4,
          "the command, move, target and Yes/No tasks do not all close for a queued win")
    check(bag.count("BattleAdminWin_IsPending") >= 3,
          "the Bag screens do not all back out for a queued win")
    party_cancel = strip_comments(function_body(party, "ShouldCancelForAdminWin"))
    check("BATTLE_PARTY_MODE_SELECT_POKEMON_NO_CANCEL" in party_cancel
          and "BATTLE_PARTY_MODE_LEARN_MOVE" in party_cancel,
          "the party cancel hook does not spare forced replacements and move learning")
    for name in ("CheckPartyPokemonScreenButtonPressed", "CheckSelectPokemonScreenButtonsPressed",
                 "CheckPokemonSummaryScreenButtonsPressed", "CheckPokemonMovesScreenButtonsPressed",
                 "CheckMoveSummaryScreenButtonsPressed"):
        check("ShouldCancelForAdminWin(battleParty)" in strip_comments(function_body(party, name)),
              f"{name} must allow the player to finish a forced switch")
    check("YES_NO_CHANGE_MON" in display and "YES_NO_NEXT_MON" in display,
          "the Yes/No hook lost its prompt types")

    # The button sits with Jump to Map in the Application window, disabled
    # whenever there is nothing to win.
    check(gui.index('"Jump to Map"') < gui.index('"Win Current Battle"') < gui.index('"Battle Lab"'),
          "Win Current Battle does not sit next to Jump to Map")
    check("BeginDisabled(winStatus != BATTLE_ADMIN_WIN_AVAILABLE)" in gui,
          "the button is not disabled out of battle")

    return errs


SPECS = {
    "trainer_double": {
        "battle_type": "trainer", "double": True, "trainer_id": 1, "seed": 42,
        "player": [
            {"species": "SPECIES_BIDOOF", "level": 12, "moves": ["MOVE_TACKLE"]},
            {"species": "SPECIES_STARLY", "level": 12, "moves": ["MOVE_QUICK_ATTACK"]},
            {"species": "SPECIES_SHINX", "level": 12, "moves": ["MOVE_SPARK"]},
        ],
        "opponent": [
            {"species": "SPECIES_GARCHOMP", "level": 50, "moves": ["MOVE_EARTHQUAKE"]},
            {"species": "SPECIES_INFERNAPE", "level": 50, "moves": ["MOVE_FLARE_BLITZ"]},
            {"species": "SPECIES_GENGAR", "level": 50, "moves": ["MOVE_SHADOW_BALL"]},
        ],
    },
    "wild": {
        "battle_type": "wild", "seed": 43,
        "player": [{"species": "SPECIES_BIDOOF", "level": 12, "moves": ["MOVE_TACKLE"]}],
        "opponent": [{"species": "SPECIES_STARAPTOR", "level": 50, "moves": ["MOVE_BRAVE_BIRD"]}],
    },
    "trainer": {
        "battle_type": "trainer", "trainer_id": 1, "seed": 44,
        "player": [{"species": "SPECIES_GARCHOMP", "level": 50,
                    "moves": ["MOVE_DRAGON_CLAW", "MOVE_EARTHQUAKE"]}],
        "opponent": [
            {"species": "SPECIES_INFERNAPE", "level": 50, "moves": ["MOVE_FLARE_BLITZ"]},
            {"species": "SPECIES_GENGAR", "level": 50, "moves": ["MOVE_SHADOW_BALL"]},
        ],
    },
}


def live_checks(build_dir, save, fast):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sim as simmod

    runner = simmod.BattleRunner(build_dir, save, seed=42, fast=fast)
    game = runner.game

    def step(frames=20, press_a=False):
        if press_a:
            game.cmd({"cmd": "press", "keys": ["A"], "frames": 2})
        game.cmd({"cmd": "step", "frames": frames})
        return runner.state()

    def start(name):
        runner.to_field()
        path = os.path.join(runner.work, "admin_win_%s.json" % name)
        with open(path, "w") as f:
            json.dump(SPECS[name], f)
        r = game.cmd({"cmd": "start_battle", "spec_path": os.path.abspath(path)})
        assert r.get("ok"), "start_battle %s failed: %s" % (name, r)
        for _ in range(300):
            st = step(20)
            if st.get("app") == "battle":
                return st
        raise AssertionError("%s battle never started" % name)

    def finish(name, st):
        """Run to the field, remembering every result the battle reported."""
        results, last = [], None
        for i in range(1500):
            if st.get("app") == "battle":
                last = st["battle"]
                results.append(last.get("result_mask", 0))
            elif st.get("app") == "field" and last is not None:
                runner._battles_run = getattr(runner, "_battles_run", 0) + 1
                assert BATTLE_RESULT_WIN in results, \
                    "%s returned to the field without a win result: %s" % (name, sorted(set(results)))
                assert set(results) <= {0, BATTLE_RESULT_WIN}, \
                    "%s reported other results on the way: %s" % (name, sorted(set(results)))
                return last
            st = step(20, press_a=(i % 4 == 3))
        raise AssertionError("%s battle did not finish; last state %s" % (name, last))

    def wait_for_menu(name, st):
        for _ in range(600):
            if st.get("app") == "battle" and st["battle"].get("waiting"):
                return st
            st = step(20, press_a=True)
        raise AssertionError("%s never reached the command menu" % name)

    try:
        runner.to_field()
        r = game.cmd({"cmd": "win_current_battle"})
        assert r == {"ok": False, "status": "no_battle"}, "out of battle: %s" % r

        # During the encounter, before any menu exists. Two of the trainer's
        # Pokemon are standing when the win lands, and a third never comes in.
        st = start("trainer_double")
        r = game.cmd({"cmd": "win_current_battle"})
        assert r.get("ok") and r["status"] == "pending", "trainer double request: %s" % r
        last = finish("trainer_double", st)
        enemies = [b for b in last["battlers"] if b["battler"] % 2 == 1]
        assert enemies and all(b["hp"] > 0 for b in enemies), \
            "nothing should have fainted: %s" % enemies
        print("admin win during a trainer double encounter: OK")

        # At the command menu, and with no request left over from that battle.
        st = wait_for_menu("wild", start("wild"))
        assert st["battle"]["admin_win"] == "available", \
            "a request lingered into the next battle: %s" % st["battle"]
        r = game.cmd({"cmd": "win_current_battle"})
        assert r.get("ok"), "wild request: %s" % r
        finish("wild", st)
        print("admin win at the command menu: OK")

        # After a move is chosen, so the turn is already running when the
        # request arrives. The current action finishes first.
        st = wait_for_menu("trainer", start("trainer"))
        game.cmd({"cmd": "battle_decide", "battler": 0, "action": "move", "move_index": 0})
        for _ in range(200):
            st = step(20)
            if st.get("app") == "battle" and not st["battle"].get("waiting"):
                break
        r = game.cmd({"cmd": "win_current_battle"})
        assert r.get("ok"), "mid-turn request: %s" % r
        finish("trainer", st)
        print("admin win mid-turn: OK")

        r = game.cmd({"cmd": "win_current_battle"})
        assert r["status"] == "no_battle", "after the last battle: %s" % r
    finally:
        runner.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", help="built tree containing main; without it only the static checks run")
    ap.add_argument("--save")
    ap.add_argument("--fast", action="store_true", help="SIM_BATTLE_FAST=1")
    args = ap.parse_args()

    errs = static_checks()
    for err in errs:
        print("admin_win: %s" % err)
    if errs:
        return 1
    print("admin win static checks: OK")
    if not args.build_dir:
        return 0

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sim as simmod
    save = args.save or next((p for p in simmod.DEFAULT_SAVES if os.path.exists(p)), None)
    if not save:
        ap.error("no test save found; pass --save")
    live_checks(args.build_dir, save, args.fast)
    print("admin win live checks: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
