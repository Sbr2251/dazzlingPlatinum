#!/usr/bin/env python3
"""The in-battle fifth-move choice, played for real in the wide layout.

    python3 tools/dazzling/test/test_wide_learn_move.py --build-dir build_macos
    DZ_GAME=build_linux/main python3 tools/dazzling/test/test_wide_learn_move.py

A spec only sets the encounter up. The test then presses FIGHT and Ember,
takes the experience the fainted opponent really pays, reads the level-up
windows, and drives the move-learning screens with keys and main-canvas taps.
That distinction matters: a scenario that queued battle decisions or jumped
straight to the menu would not prove that a player who levels up in battle
stays on the 342 px battle canvas.

The encounter is tuned so it cannot drift. Chimchar starts at the exact
level-8 experience threshold (314), and a level-10 Shedinja pays
floor(95 * 10 / 7) = 135 points. Ember is super-effective against Wonder
Guard and Shedinja has 1 HP, so the KO is certain; 449 points is level 9 but
not level 10, and Chimchar's learnset offers Taunt as a fifth move at 9.

Screen detection doesn't rest on app=battle. The test waits for the
wide_layout learn probe, checks the labels the game actually printed through
the changes recorder (LEARN A MOVE, the move names, the review prompt), and
checks that the captured frame has a drawn right-hand side. Every wait has a
frame budget and names what it was waiting for, because a hang here otherwise
looks like every other battle hang.
"""

import argparse
import json
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "dazzling"))
from repro_lib import ReproSession  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "fixture_field.sav")
TAUNT = 269  # generated/moves.txt, 0-indexed

# Main-canvas (342x192) centres of the rectangles in
# src/battle/battle_learn_move_wide.c, where one table drives the drawing and
# the hit test. If that table moves, these move with it.
TAP_MOVE = [(40, 60), (120, 60), (40, 100), (120, 100), (120, 140)]
TAP_CONTEST_CHIP = (220, 12)
TAP_HINT_A = (249, 180)
TAP_REVIEW_CONTEST = (42, 156)
TAP_REVIEW_CONFIRM = (168, 156)
TAP_REVIEW_BACK = (296, 156)


def bmp_stats(path):
    """Size and colour spread of a BMP, with nothing beyond the stdlib."""
    data = open(path, "rb").read()
    assert data[:2] == b"BM", f"{path} isn't a BMP"
    offset = struct.unpack_from("<I", data, 10)[0]
    width, height = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0] // 8
    height = abs(height)
    stride = (width * bpp + 3) // 4 * 4
    colours = set()
    right = set()
    dark = sampled = pad_dark = pad_sampled = 0
    top_down = struct.unpack_from("<i", data, 22)[0] < 0
    for y in range(0, height, 4):
        source_y = y if top_down else height - 1 - y
        row = data[offset + source_y * stride: offset + (source_y + 1) * stride]
        for x in range(0, width, 4):
            px = bytes(row[x * bpp:x * bpp + 3])
            colours.add(px)
            if x >= width // 2:
                right.add(px)
            sampled += 1
            dark += sum(px) < 24
            # The foe's pad and the arena around it. A healthy battle has
            # almost no black here; a restore that loses the stage or the
            # healthbox tiles fills a third of it.
            if width * 0.5 <= x < width * 0.9 and height * 0.35 <= y < height * 0.55:
                pad_sampled += 1
                pad_dark += sum(px) < 24
    return {"width": width, "height": height, "colours": len(colours),
            "right_colours": len(right), "dark_fraction": dark / max(1, sampled),
            "arena_dark_fraction": pad_dark / max(1, pad_sampled)}


class Driver:
    def __init__(self, session, out):
        self.s = session
        self.out = out
        self.events = []
        self.shots = {}
        self.recording = None
        self.case = ""

    # -- protocol helpers -------------------------------------------------
    def cmd(self, obj):
        return self.s.cmd(obj)

    def state(self):
        self.events.extend(self.cmd({"cmd": "battle_events"}).get("events") or [])
        return self.s.state()

    def wide(self):
        reply = self.cmd({"cmd": "wide_layout"})
        assert reply.get("ok"), f"wide_layout isn't available: {reply}"
        return reply

    def texts(self):
        reply = self.cmd({"cmd": "changes", "action": "peek", "id": self.recording})
        assert reply.get("ok"), f"changes peek failed: {reply}"
        out = {}
        for item in (reply.get("changes") or {}).get("texts") or []:
            if isinstance(item, dict):
                out[item["text"]] = item.get("count", 1)
            else:
                out[item] = 1
        return out

    def text_count(self, needle):
        return sum(n for text, n in self.texts().items() if needle in text)

    def wait(self, what, predicate, budget=2000, step=20):
        waited = 0
        last = None
        while waited <= budget:
            last = predicate()
            if last:
                return last
            self.s.step(step)
            waited += step
        raise AssertionError(
            f"{self.case}: timed out after {budget} frames waiting for {what}; "
            f"state={json.dumps(self.s.state())} wide={self.wide()} "
            f"texts={list(self.texts())[-12:]} stderr={self.s.stderr_tail(12)}")

    def wait_text(self, needle, baseline=0, budget=3000):
        return self.wait(f"text {needle!r} (baseline {baseline})",
                         lambda: self.text_count(needle) > baseline or None, budget)

    def key(self, key, settle=24):
        self.s.press([key], frames=8)
        if settle:
            self.s.step(settle)

    def tap(self, point, settle=30):
        reply = self.cmd({"cmd": "main_tap", "x": point[0], "y": point[1]})
        assert reply.get("ok"), f"main_tap {point} refused: {reply}; wide={self.wide()}"
        self.s.step(settle)

    def shot(self, name, drawn=True, battle=False):
        path = self.s.screenshot(f"{self.case}_{name}")
        stats = bmp_stats(path if path.endswith(".bmp") else path[:-4] + ".bmp")
        self.shots[f"{self.case}_{name}"] = stats
        if drawn:
            assert stats["colours"] > 40 and stats["right_colours"] > 20, \
                f"{name} doesn't look drawn: {stats} ({path})"
            assert stats["dark_fraction"] < 0.45, \
                f"{name} is mostly black, as the side-by-side layout was: {stats}"
        if battle:
            assert stats["arena_dark_fraction"] < 0.05, \
                f"{name}: the battle arena didn't come back intact: {stats} ({path})"
        print(f"  shot {self.case}_{name}: {stats}")
        return path

    def expect_wide_battle(self, where, **learn):
        w = self.wide()
        assert w["wide"] and w["scene"] == "battle" and w["canvas_width"] == 342 \
            and not w["dual_screen"], f"{where} left the wide battle canvas: {w}"
        for key, want in learn.items():
            assert w.get(key) == want, f"{where}: wide_layout {key}={w.get(key)}, wanted {want} ({w})"
        return w

    def expect_texts(self, where, *needles):
        texts = self.texts()
        for needle in needles:
            assert any(needle in text for text in texts), \
                f"{where}: the game never printed {needle!r}; recent texts={list(texts)[-16:]}"

    # -- the shared player flow ------------------------------------------
    def boot(self):
        reply = self.cmd({"cmd": "import_save", "path": FIXTURE})
        assert reply.get("ok"), reply
        self.wait("the field after a direct boot",
                  lambda: (lambda st: st if st.get("app") == "field" and st.get("field_ready") else None)(self.state()),
                  budget=3000, step=10)
        self.s.step(30)

    def reach_learn(self, moves, contest):
        """From the field to the fifth-move choice, with real keys and EXP."""
        self.wait("a ready field",
                  lambda: (lambda st: st if st.get("app") == "field" and st.get("field_ready") else None)(self.state()),
                  budget=3000)
        reply = self.cmd({"cmd": "set_flag", "name": "FLAG_CONTEST_HALL_VISITED", "value": bool(contest)})
        assert reply.get("ok"), reply
        reply = self.cmd({"cmd": "changes", "action": "begin", "everything": True})
        assert reply.get("ok"), reply
        self.recording = reply["id"]
        self.events = []

        spec = {
            "battle_type": "wild", "seed": 7, "text_speed": "fast",
            "restore_party": False,
            "player": [{"species": "SPECIES_CHIMCHAR", "level": 8,
                        "moves": moves, "ivs": [31] * 6}],
            "opponent": [{"species": "SPECIES_SHEDINJA", "level": 10,
                          "moves": ["MOVE_SPLASH"], "ivs": [0] * 6}],
        }
        spec_path = os.path.join(self.out, f"{self.case}_spec.json")
        with open(spec_path, "w") as f:
            json.dump(spec, f, indent=1)
        reply = self.cmd({"cmd": "start_battle", "spec_path": spec_path})
        assert reply.get("ok"), reply

        st = self.wait("the battle command menu",
                       lambda: (lambda x: x if (x.get("battle") or {}).get("waiting") else None)(self.state()),
                       budget=3000)
        battlers = {b["battler"]: b for b in st["battle"]["battlers"]}
        assert battlers[0]["level"] == 8 and battlers[0].get("exp") == 314, battlers
        assert battlers[1]["species"] == "SPECIES_SHEDINJA" and battlers[1]["hp"] == 1, battlers
        assert st["party"][0]["moves"] == moves, st["party"]
        self.s.step(60)
        self.expect_wide_battle("command menu", main_touch=True, learn_active=False)
        self.shot("01_command")

        self.key("A", settle=60)  # FIGHT is highlighted; Ember is slot 0
        self.shot("02_moves")
        self.expect_texts("move menu", "Ember", "CANCEL")
        self.key("A", settle=0)  # Ember

        self.wait_text("135 Exp", budget=3000)
        st = self.state()
        mine = st["battle"]["battlers"][0]
        assert mine.get("exp") == 449, f"the real EXP payout changed: {mine}"
        assert any(e.get("type") == "faint" and e.get("battler") == 1 for e in self.events), self.events
        self.shot("03_exp")

        self.wait_text("Max. HP", budget=2500)  # gauge, level-up effect, stat differences
        self.s.step(30)
        assert self.state()["battle"]["battlers"][0]["level"] == 9
        self.shot("04_stat_diff")
        self.key("A", settle=30)  # true stats
        self.shot("05_stat_true")

        baseline = self.text_count("Make it forget")
        self.key("A", settle=0)
        self.wait_text("Make it forget", baseline, budget=2000)
        self.s.step(90)  # the Yes/No menu opens after the prompt prints
        self.expect_texts("forget prompt", "wants to learn", "Taunt", "more than four moves")
        self.expect_wide_battle("forget prompt", main_touch=True, learn_active=False)
        self.shot("06_yesno")
        return self.open_learn()

    def open_learn(self):
        """Answer Yes to 'Make it forget another move?' and wait for the choice."""
        self.key("A", settle=0)  # Yes is highlighted and the cursor hasn't moved
        self.wait("the learn-move screen (learn_active)",
                  lambda: self.wide() if self.wide().get("learn_active") else None,
                  budget=2000, step=10)
        self.s.step(30)  # the screen ignores input for its first 8 frames
        w = self.expect_wide_battle("learn screen", main_touch=True, learn_active=True,
                                    learn_review=False, learn_slot=0, learn_focus=0,
                                    learn_move=TAUNT, learn_contest=False,
                                    learn_hm_blocked=False)
        # The contest chip takes the header's room, so the title is
        # deliberately absent when contest stats are unlocked.
        labels = ["KNOWN MOVES", "NEW MOVE", "Which move should be forgotten?", "Ember", "Taunt"]
        if not w.get("learn_contest_unlocked"):
            labels.append("LEARN A MOVE")
        self.expect_texts("learn screen", *labels)
        return w

    def decline_to_give_up(self, baseline):
        self.wait_text("give up on", baseline, budget=2000)
        self.s.step(90)
        self.expect_wide_battle("give-up prompt", learn_active=False)

    def finish_battle(self, final_text):
        st = self.wait("the field after the battle",
                       lambda: (lambda x: x if x.get("app") == "field" and x.get("field_ready") else None)(self.state()),
                       budget=4000)
        self.expect_texts("battle end", final_text)
        report = self.cmd({"cmd": "changes", "action": "report", "id": self.recording})
        assert report.get("ok"), report
        battles = (report.get("changes") or {}).get("battles") or []
        assert battles and battles[-1].get("result") == "won", battles
        return st


def case_keys(d):
    """Keys only: a locked contest toggle, the full grid, an HM that won't
    go, review focus, and a confirmed forget."""
    d.case = "keys"
    d.reach_learn(["MOVE_EMBER", "MOVE_CUT", "MOVE_LEER", "MOVE_GROWL"], contest=False)
    d.expect_wide_battle("learn", learn_contest_unlocked=False)
    d.shot("07_learn")

    # The grid, including the incoming move. Up from the top row would reach
    # the contest toggle, which isn't on screen in this save.
    tour = [("UP", 0), ("RIGHT", 1), ("DOWN", 3), ("LEFT", 2), ("DOWN", 4),
            ("UP", 3), ("LEFT", 2), ("UP", 0)]
    for key, focus in tour:
        d.key(key)
        d.expect_wide_battle(f"cursor {key}", learn_active=True, learn_review=False,
                             learn_focus=focus, learn_slot=focus)

    d.key("RIGHT")  # Cut, an HM
    d.key("A")
    d.expect_wide_battle("HM review", learn_review=True, learn_slot=1, learn_focus=0,
                         learn_hm_blocked=False)
    d.expect_texts("HM review", "Forget this move?", "FORGET", "Cut")
    d.shot("08_review_cut")
    d.key("A")  # confirm: the classic rule keeps the screen put
    d.expect_wide_battle("HM blocked", learn_active=True, learn_review=True,
                         learn_slot=1, learn_hm_blocked=True)
    d.expect_texts("HM blocked", "HM moves can't be forgotten now.")
    d.shot("09_hm_blocked")

    d.key("B")
    d.expect_wide_battle("back to select", learn_review=False, learn_focus=1,
                         learn_slot=1, learn_hm_blocked=False)
    d.key("DOWN")  # Growl
    d.key("A")
    d.expect_wide_battle("Growl review", learn_review=True, learn_slot=3, learn_focus=0)
    d.shot("10_review_growl")
    d.key("RIGHT")
    d.expect_wide_battle("review back focus", learn_review=True, learn_focus=1)
    d.key("LEFT")
    d.expect_wide_battle("review confirm focus", learn_review=True, learn_focus=0)
    d.key("A", settle=0)

    d.wait("the learn screen to close",
           lambda: d.wide() if not d.wide().get("learn_active") else None, budget=1000, step=10)
    d.s.step(60)
    d.expect_wide_battle("return to battle", learn_active=False)
    d.shot("11_return_battle", battle=True)
    st = d.finish_battle("learned\nTaunt")
    mon = st["party"][0]
    assert mon["species"] == "SPECIES_CHIMCHAR" and mon["level"] == 9, mon
    assert mon["moves"] == ["MOVE_EMBER", "MOVE_CUT", "MOVE_LEER", "MOVE_TAUNT"], mon
    print(f"keys: PASS {mon}")


def case_taps(d):
    """Taps and both ways out: the contest views, tap-to-focus then
    tap-to-review, confirming the new move (a decline), refusing to give up,
    then backing out and giving up for good."""
    d.case = "taps"
    d.reach_learn(["MOVE_EMBER", "MOVE_SCRATCH", "MOVE_LEER", "MOVE_GROWL"], contest=True)
    d.expect_wide_battle("learn", learn_contest_unlocked=True)
    d.shot("07_learn")

    d.key("UP")  # the contest toggle is reachable once it's unlocked
    d.expect_wide_battle("contest focus", learn_focus=5)
    d.key("A")
    d.expect_wide_battle("contest select", learn_focus=5, learn_contest=True)
    d.shot("08_contest_select")
    d.tap(TAP_CONTEST_CHIP)
    d.expect_wide_battle("battle select again", learn_contest=False)

    d.tap(TAP_MOVE[3])  # first tap only focuses Growl
    d.expect_wide_battle("tap focus", learn_review=False, learn_focus=3, learn_slot=3)
    d.tap(TAP_MOVE[3])  # second tap on the focused move reviews it
    d.expect_wide_battle("tap review", learn_review=True, learn_slot=3)
    d.tap(TAP_REVIEW_CONTEST)
    d.expect_wide_battle("contest review", learn_review=True, learn_contest=True)
    d.shot("09_contest_review")
    d.tap(TAP_REVIEW_BACK)
    d.expect_wide_battle("tap back", learn_review=False, learn_focus=3, learn_slot=3)

    d.tap(TAP_MOVE[4])  # Taunt itself
    d.expect_wide_battle("incoming focus", learn_focus=4, learn_slot=4)
    d.tap(TAP_HINT_A)
    d.expect_wide_battle("incoming review", learn_review=True, learn_slot=4)
    d.expect_texts("incoming review", "Keep your old moves?")
    d.shot("10_review_new")
    give_up = d.text_count("give up on")
    d.tap(TAP_REVIEW_CONFIRM, settle=0)  # confirming the new move declines it
    d.wait("the learn screen to close",
           lambda: d.wide() if not d.wide().get("learn_active") else None, budget=1000, step=10)
    d.expect_wide_battle("return to battle", learn_active=False)
    d.decline_to_give_up(give_up)
    d.shot("11_give_up", battle=True)

    # B is 'don't give up', and it leaves the Yes/No cursor on the top row,
    # so the repeated forget prompt still answers Yes with A.
    baseline = d.text_count("Make it forget")
    d.key("B", settle=0)
    d.wait_text("Make it forget", baseline, budget=2500)
    d.s.step(90)
    d.open_learn()
    d.shot("12_learn_again")
    give_up = d.text_count("give up on")
    d.key("B", settle=0)  # back out of the list entirely
    d.wait("the learn screen to close",
           lambda: d.wide() if not d.wide().get("learn_active") else None, budget=1000, step=10)
    d.expect_wide_battle("return to battle again", learn_active=False)
    d.decline_to_give_up(give_up)
    d.key("A", settle=0)  # give up, the highlighted answer
    st = d.finish_battle("did not learn")
    mon = st["party"][0]
    assert mon["level"] == 9, mon
    assert mon["moves"] == ["MOVE_EMBER", "MOVE_SCRATCH", "MOVE_LEER", "MOVE_GROWL"], mon
    print(f"taps: PASS {mon}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-dir", default=None,
                    help="build directory holding main (default: $DZ_GAME's directory, else auto-detect)")
    ap.add_argument("--out", default="/tmp/dz-wide-learn-move")
    ap.add_argument("--cases", default="keys,taps")
    ap.add_argument("--renderer", default="gpu")
    ap.add_argument("--scale", type=int, default=1)
    args = ap.parse_args()

    build = args.build_dir
    if not build and os.environ.get("DZ_GAME"):
        build = os.path.dirname(os.path.abspath(os.environ["DZ_GAME"]))
    os.makedirs(args.out, exist_ok=True)
    env = {"SIM_HEADLESS_INTERACTIVE_FX": "1", "SIM_FX_BATTLEHUD": "1",
           "SIM_WATCHDOG_SEC": "0", "SIM_BOOT_DIRECT_SAVE": "1"}
    started = time.time()
    session = ReproSession(build_dir=build, save=FIXTURE, layout="wide",
                           renderer=args.renderer, cine=False,
                           resolution_scale=args.scale, extra_env=env, out_dir=args.out)
    session.start()
    try:
        d = Driver(session, args.out)
        d.boot()
        cases = {"keys": case_keys, "taps": case_taps}
        for name in args.cases.split(","):
            cases[name.strip()](d)
        with open(os.path.join(args.out, "shots.json"), "w") as f:
            json.dump(d.shots, f, indent=1)
    finally:
        session.close()
    print(f"all cases passed in {time.time() - started:.0f}s; screenshots in {args.out}")


if __name__ == "__main__":
    main()
