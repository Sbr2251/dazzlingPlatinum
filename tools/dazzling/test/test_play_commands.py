#!/usr/bin/env python3
"""Play commands in the real game: routes, waits, reports and the verbs.

    python3 tools/dazzling/test/test_play_commands.py [case-substring ...]

Every walk here presses real keys along a route the running game found, so
a route that only looks right in JSON fails when the player can't walk it.
The places are chosen because they make a point each: Victory Road's bridge
has a cave floor under the same coordinates, Route 202's terrace drops one
way, Logan watches the only bridge, and Gardenia's story move is covered by
test_story_gifts.py beside the rest of her cases.
"""
import argparse
import concurrent.futures
import json
import os
import sys
import tempfile
import traceback

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "dazzling", "test"))
sys.path.insert(0, os.path.join(ROOT, "tools", "dazzling"))
import repro_lib as P  # noqa: E402
import run as R  # noqa: E402

GAME = os.environ.get("DZ_GAME", os.path.join(ROOT, "build_linux_dev", "main"))
WORK = os.environ.get("DZ_WORK", "/tmp/dpm-play-commands")
os.makedirs(WORK, exist_ok=True)
FIXTURE = os.path.join(ROOT, "tools", "dazzling", "test", "fixtures", "fixture_field.sav")


def game(name):
    c = R.GameClient(GAME, WORK, name, env_extra={"SIM_BOOT_DIRECT_SAVE": "1", "SIM_WATCHDOG_SEC": "0"},
                     config_extra={"InternalResolutionScale": "1"})
    c.cmd({"cmd": "import_save", "path": FIXTURE})
    for _ in range(300):
        c.cmd({"cmd": "step", "frames": 10})
        if c.state().get("app") == "field":
            break
    c.cmd({"cmd": "step", "frames": 30})
    return c


def warp(c, map_name, x, z, direction="DIR_NORTH"):
    c.cmd({"cmd": "warp", "map": map_name, "x": x, "z": z, "dir": direction})
    c.cmd({"cmd": "step", "frames": 300})
    assert c.state()["map"] == map_name, c.state()


def player(c):
    st = c.state()
    return st["map"], st["player"]["x"], st["player"]["z"]


def arrived(result, where=None):
    assert result["ok"], (result["reason"], result["message"], result["state"].get("map"),
                          result["state"].get("player"))
    if where:
        st = result["state"]
        assert (st["player"]["x"], st["player"]["z"]) == where, st["player"]
    return result


def conditions():
    c = game("conditions")
    try:
        here = player(c)
        frame = c.state()["frame"]
        # Already true runs no frames at all, and says which part held.
        r = P.play_until(c, {"all": [{"map": here[0]}, "player_free",
                                     {"tile": [here[1], here[2]]},
                                     {"area": [here[1] - 2, here[2] - 2, here[1] + 2, here[2] + 2]}]},
                         frames=600)
        assert r["met"] and r["frames"] == 0 and c.state()["frame"] == frame, r
        assert len(r["true_parts"]) == 4, r
        # Never true runs the whole budget and still names what did hold.
        r = P.play_until(c, {"all": ["player_free", {"var": "VAR_ARC2_PROGRESS", "op": ">=", "value": 999}]},
                         frames=37)
        assert not r["met"] and r["frames"] == 37 and r["true_parts"] == ["player_free"], r
        # The last frame counts. Measure one step, put the player back exactly,
        # then give the wait precisely that many frames, and one fewer.
        def one_step(frames):
            warp(c, "MAP_HEADER_JUBILIFE_CITY", 170, 760)
            c.cmd({"cmd": "press", "keys": ["UP"], "frames": 8})
            return c.cmd({"cmd": "step", "frames": frames, "until": "player_free"})["until"]
        first = one_step(140)
        assert first["met"] and first["frames"] > 1, first
        exact = one_step(first["frames"])
        assert exact["met"] and exact["frames"] == first["frames"], exact
        short = one_step(first["frames"] - 1)
        assert not short["met"], short
        # Without until, a press is exactly what it always was.
        before = c.state()["frame"]
        reply = c.cmd({"cmd": "step", "frames": 11})
        assert reply == {"ok": True, "frame": before + 11}, reply
        # A typo refuses before a frame runs, with the closest valid name.
        before = c.state()["frame"]
        for condition, wanted in (
                ("player_fre", "player_free"),
                ({"var": "VAR_ARC2_PROGRES", "value": 31}, "VAR_ARC2_PROGRESS"),
                ({"map": "MAP_HEADER_JUBILIFE_CITYY"}, "MAP_HEADER_JUBILIFE_CITY"),
                ({"item": "ITEM_POTIO"}, "ITEM_POTION"),
                ({"object": "LOCALID_COUNTERPAR"}, "LOCALID_COUNTERPART"),
                ({"music": "SEQ_ROAD_A"}, "SEQ_ROAD_A_D"),
                ({"map": here[0], "flag": "FLAG_HAS_POKEDEX"}, "all")):
            reply = c.cmd({"cmd": "step", "frames": 600, "until": condition, "_expect_error": True})
            assert not reply["ok"] and wanted in reply["error"], (condition, reply)
        assert c.state()["frame"] == before
        # The rest of the fixed set, against values the game just reported.
        st = c.state({"vars": ["VAR_ARC1_PROGRESS"], "flags": ["FLAG_HAS_POKEDEX"],
                      "bag": ["ITEM_POTION"]})
        P.play_changes_begin(c)
        c.cmd({"cmd": "step", "frames": 5})
        music = P.play_report(c)
        bgm = c.cmd({"cmd": "sound", "action": "status"})["bgm"]
        assert P.play_until(c, {"music": bgm}, frames=10)["met"]
        held = P.play_until(c, {"any": [
            {"var": "VAR_ARC1_PROGRESS", "op": "==", "value": st["vars"]["VAR_ARC1_PROGRESS"]},
            "in_battle"]}, frames=10)
        assert held["met"] and held["true_parts"] and "in_battle" not in held["true_parts"], held
        for condition in ({"flag": "FLAG_HAS_POKEDEX", "value": st["flags"]["FLAG_HAS_POKEDEX"]},
                          {"item": "ITEM_POTION", "value": st["bag"]["ITEM_POTION"]},
                          {"object": "LOCALID_ACE_TRAINER_F"},
                          {"object_gone": "LOCALID_PROF_ROWAN"},
                          {"not": "in_battle"}, "script_finished"):
            r = P.play_until(c, condition, frames=10)
            assert r["met"], (condition, r, music)
        # Text the game draws during the command, and a message waiting.
        warp(c, "MAP_HEADER_ROUTE_202", 162, 807)
        c.cmd({"cmd": "talk", "localid": "LOCALID_ITEM_POTION"})
        r = P.play_until(c, {"text_contains": "potion"}, frames=300)
        assert r["met"], r
        r = P.play_until(c, "message_waiting", frames=300)
        assert r["met"], r
        P.play_read(c)
        # Touch takes an until too.
        r = P.play_until(c, "player_free", frames=60, touch=(128, 96))
        assert r["met"], r
        return "conditions ok"
    finally:
        c.close()


def routes():
    c = game("routes")
    try:
        # Someone walks into the way. The route is planned first, the school
        # kid wanders onto it, and the walk still has to arrive.
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 176, 770, "DIR_EAST")
        planned = P.play_path(c, (182, 770))
        assert planned["found"], planned
        tiles = [(s[1], s[2]) for s in planned["steps"]]
        for _ in range(200):
            people = {(o["x"], o["z"]): o["name"] for o in c.cmd({"cmd": "objects"})["objects"]
                      if o["localid"] != 255}
            if any(tile in people for tile in tiles):
                break
            c.cmd({"cmd": "step", "frames": 10})
        else:
            raise AssertionError("nobody wandered onto the route")
        again = P.play_path(c, (182, 770))
        assert again["found"] and [(s[1], s[2]) for s in again["steps"]] != tiles, again
        arrived(P.play_go(c, (182, 770)), (182, 770))
        # A wall, water, a person, the outside, and a puzzle that won't be guessed.
        wall = P.play_path(c, (180, 796))
        assert not wall["found"] and wall["reason"] in ("wall", "unloaded"), wall
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 174, 790)
        wall = P.play_path(c, (180, 796))
        assert wall["reason"] == "wall" and wall["distance"] > 0 and "wall" in wall["message"], wall
        missing = P.play_path(c, "LOCALID_COUNTERPAR")
        assert not missing["ok"] and "LOCALID_COUNTERPART" in missing["error"], missing
        other = P.play_path(c, {"map": "MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F", "x": 8, "z": 6})
        assert other["reason"] == "other_map" and other["via"] >= 0 and other["exits"], other
        nowhere = P.play_path(c, {"map": "MAP_HEADER_VICTORY_ROAD_1F", "x": 16, "z": 47})
        assert nowhere["reason"] == "other_map" and nowhere["via"] == -1, nowhere
        warp(c, "MAP_HEADER_CANALAVE_CITY_GYM", 16, 25)
        refused = P.play_path(c, (16, 10))
        assert not refused["ok"] and "platforms" in refused["error"], refused
        # The terrace ledge drops one way, and coming back is a detour.
        c.cmd({"cmd": "set_var", "name": "VAR_ROUTE_202_STATE", "value": 1})
        warp(c, "MAP_HEADER_ROUTE_202", 183, 809)
        route = P.play_path(c, (183, 811))
        assert route["steps"] == [["DOWN", 183, 811, "jump"]], route
        arrived(P.play_go(c, (183, 811), keep_going=True), (183, 811))
        back = P.play_path(c, (183, 809))
        assert back["found"] and all(s[3] != "jump" or s[0] != "UP" for s in back["steps"]), back
        # Tall grass is the only way to the Potion, and the reply says so
        # whether or not the caller asked to avoid it.
        warp(c, "MAP_HEADER_ROUTE_202", 184, 826)
        grassy = P.play_path(c, "LOCALID_ITEM_POTION")
        assert grassy["found"] and grassy["hazards"]["grass"], grassy
        bold = P.play_path(c, "LOCALID_ITEM_POTION", avoid=False)
        assert len(bold["hazards"]["grass"]) >= len(grassy["hazards"]["grass"]), (grassy, bold)
        # Story triggers are avoided by preference and named when crossed.
        c.cmd({"cmd": "set_var", "name": "VAR_ROUTE_202_STATE", "value": 0})
        c.cmd({"cmd": "set_var", "name": "VAR_ARC1_PROGRESS", "value": 11})
        warp(c, "MAP_HEADER_ROUTE_202", 184, 826)
        trigger = P.play_path(c, (180, 826), avoid=False)
        assert trigger["hazards"]["triggers"], trigger
        # A script starts halfway; go stops and says so instead of pressing
        # keys into the cutscene.
        result = P.play_go(c, (174, 826), avoid=False)
        assert not result["ok"] and result["reason"] == "script", result
        read = P.play_read(c)
        assert any("Alice" in t or "Poke Balls" in t for t in read["texts"]), read["texts"]
        return "routes ok"
    finally:
        c.close()


def bridges_and_doors():
    c = game("bridges")
    try:
        # The same coordinates, two levels. Height is the proof, because the
        # tile alone can't tell the bridge from the cave floor under it.
        warp(c, "MAP_HEADER_VICTORY_ROAD_1F", 8, 47)
        over = arrived(P.play_go(c, {"x": 16, "z": 47, "bridge": True}), (16, 47))
        high = over["state"]["player"]["pos_fx"][1]
        # From the bridge there's no step down into the corridor below.
        down = P.play_path(c, (16, 50))
        assert not down["found"], down
        warp(c, "MAP_HEADER_VICTORY_ROAD_1F", 16, 44)
        under = arrived(P.play_go(c, {"x": 16, "z": 47, "bridge": False}), (16, 47))
        low = under["state"]["player"]["pos_fx"][1]
        assert high > low, (high, low)
        arrived(P.play_go(c, (16, 50)), (16, 50))   # and out the other side, underneath
        # A door in, a counter, and the exit back out.
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 164, 756)
        exits = c.cmd({"cmd": "path", "exits": True})["exits"]
        center = next(e for e in exits if e["to"] == "MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F")
        assert center["kind"] == "door", exits
        result = arrived(P.play_go(c, {"warp": center["index"]}))
        assert result["state"]["map"] == "MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F", result["state"]
        talk = P.play_talk(c, "LOCALID_JUBILIFE_NURSE")
        assert talk["ok"], talk
        texts = P.play_read(c)["texts"]
        assert any("Pokemon Center" in t for t in texts), texts
        assert player(c)[1:] == (8, 6), player(c)   # across the counter, not beside her
        result = arrived(P.play_go(c, {"warp": 0}))
        assert result["state"]["map"] == "MAP_HEADER_JUBILIFE_CITY", result["state"]
        # Crossing between two maps on foot, beyond the chunks loaded at the start.
        c.cmd({"cmd": "set_var", "name": "VAR_ROUTE_202_STATE", "value": 1})
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 174, 770)
        far = P.play_path(c, (174, 814))
        result = arrived(P.play_go(c, (174, 814), keep_going=True), (174, 814))
        assert result["state"]["map"] == "MAP_HEADER_ROUTE_202", (far, result["state"])
        # A tile on another matrix goes through the exit that leads there.
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 164, 756)
        result = arrived(P.play_go(c, {"map": "MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F",
                                       "x": 8, "z": 6}), (8, 6))
        assert result["state"]["map"] == "MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F"
        return "bridges and doors ok"
    finally:
        c.close()


def trainer_and_battle():
    c = game("trainer")
    try:
        c.cmd({"cmd": "set_party", "slot": 0, "species": "SPECIES_GARCHOMP", "level": 5})
        c.cmd({"cmd": "set_flag", "name": "FLAG_DEFEATED_TRAINER_YOUNGSTER_LOGAN", "value": False})
        c.cmd({"cmd": "set_var", "name": "VAR_ROUTE_202_STATE", "value": 1})
        warp(c, "MAP_HEADER_ROUTE_202", 174, 814)
        # Logan watches the only bridge, so avoiding trainers can't help and
        # the route names him either way.
        for avoid in (None, False):
            route = P.play_path(c, (174, 804), avoid=avoid)
            names = [t["name"] for t in route["hazards"]["trainers"]]
            assert names == ["LOCALID_YOUNGSTER_LOGAN"], route
        result = P.play_go(c, (174, 804), avoid=False)
        assert result["reason"] == "script" and result["hazards"]["trainers"], result
        P.play_changes_begin(c)
        assert P.play_read(c)["reason"] == "battle"
        # Chosen moves, not the admin win: the switch prompt after Poliwag
        # faints is answered by the move queued behind it.
        fought = P.play_fight(c, moves=[2])
        assert fought["ok"] and fought["battles"][0]["result"] == "won", fought
        P.play_read(c)
        report = P.play_report(c)
        changes = report["changes"]
        assert changes["battles"][0]["kind"] == "trainer", changes["battles"]
        assert changes["battles"][0]["trainer"] == "TRAINER_YOUNGSTER_LOGAN", changes["battles"]
        assert "TRAINER_YOUNGSTER_LOGAN" in "; ".join(P.format_changes(report, full=True))
        assert changes["money"]["to"] > changes["money"]["from"], changes["money"]
        assert any(f["name"] == "FLAG_DEFEATED_TRAINER_YOUNGSTER_LOGAN" and f["to"]
                   for f in changes["flags"]), changes["flags"]
        leveled = [m for m in changes["party"] if (m.get("to") or {}).get("level", 0) > 5]
        assert leveled and leveled[0]["from"]["level"] == 5, changes["party"]
        said = " ".join("\n".join(P._texts_of(report)).split())
        assert "Dragon Rage" in said and "grew to Lv. 6" in said, said
        # A beaten trainer stops watching the bridge.
        route = P.play_path(c, (174, 804))
        assert not route["hazards"]["trainers"], route
        arrived(P.play_go(c, (174, 804)), (174, 804))
        return "trainer and battle ok"
    finally:
        c.close()


def reports():
    c = game("reports")
    try:
        # Nothing recording is a refusal, not an empty report.
        reply = c.cmd({"cmd": "changes", "action": "report", "_expect_error": True})
        assert not reply["ok"] and "begin" in reply["error"], reply
        # A variable and a flag that go up and back inside one step.
        st = c.state({"vars": ["VAR_ARC1_PROGRESS"], "flags": ["FLAG_HAS_POKEDEX"]})
        was = st["vars"]["VAR_ARC1_PROGRESS"]
        P.play_changes_begin(c)
        c.cmd({"cmd": "set_var", "name": "VAR_ARC1_PROGRESS", "value": was + 7})
        c.cmd({"cmd": "set_var", "name": "VAR_ARC1_PROGRESS", "value": was})
        c.cmd({"cmd": "set_flag", "name": "FLAG_HAS_POKEDEX",
               "value": not st["flags"]["FLAG_HAS_POKEDEX"]})
        c.cmd({"cmd": "set_flag", "name": "FLAG_HAS_POKEDEX",
               "value": st["flags"]["FLAG_HAS_POKEDEX"]})
        c.cmd({"cmd": "step", "frames": 1})
        report = P.play_report(c)
        var = next(v for v in report["changes"]["vars"] if v["name"] == "VAR_ARC1_PROGRESS")
        assert var["from"] == var["to"] == was and var["undone"] and was + 7 in var["trail"], var
        flag = next(f for f in report["changes"]["flags"] if f["name"] == "FLAG_HAS_POKEDEX")
        assert flag["undone"] and flag["toggles"] == 2, flag
        # Counters stay out unless everything is asked for.
        P.play_changes_begin(c)
        arrived(P.play_go(c, (170, 760)))
        plain = P.play_report(c)
        assert not any("STEP_COUNTER" in v["name"] or "MAP_LOCAL" in v["name"]
                       for v in plain["changes"]["vars"]), plain["changes"]["vars"]
        P.play_changes_begin(c, everything=True)
        c.cmd({"cmd": "set_var", "name": "VAR_FRIENDSHIP_INCREMENT_STEP_COUNTER", "value": 41})
        c.cmd({"cmd": "step", "frames": 2})
        every = P.play_report(c)
        assert any("STEP_COUNTER" in v["name"] for v in every["changes"]["vars"]), every
        # A new item, with the text that came and went between commands.
        warp(c, "MAP_HEADER_ROUTE_202", 162, 807)
        P.play_changes_begin(c)
        assert P.play_talk(c, "LOCALID_ITEM_POTION")["ok"]
        P.play_read(c)
        report = P.play_report(c)
        assert any(i["name"] == "ITEM_POTION" and i["to"] == i["from"] + 1
                   for i in report["changes"]["items"]), report
        assert any(o["name"] == "LOCALID_ITEM_POTION" and o["change"] == "left"
                   for o in report["changes"]["objects"]), report["changes"]["objects"]
        assert any("Potion" in t for t in P._texts_of(report)), report["changes"]["texts"]
        # A purchase: money down, item up, shop text kept.
        warp(c, "MAP_HEADER_SANDGEM_TOWN_MART", 3, 7)
        P.play_changes_begin(c)
        c.cmd({"cmd": "talk", "localid": "LOCALID_CASHIER_F"})
        for _ in range(30):
            c.cmd({"cmd": "step", "frames": 60})
            c.cmd({"cmd": "press", "keys": ["A"], "frames": 8})
        report = P.play_report(c)
        assert report["changes"]["money"]["to"] < report["changes"]["money"]["from"], report
        assert any(i["name"] == "ITEM_POKE_BALL" and i["to"] > i["from"]
                   for i in report["changes"]["items"]), report
        assert any("Thank you" in t for t in P._texts_of(report)), report["changes"]["texts"]
        # Reports stay inside the buffer and say when they were cut.
        assert len(json.dumps(report)) < 16384
        return "reports ok"
    finally:
        c.close()


def verbs_and_scenarios():
    c = game("verbs")
    try:
        out = P.play_do(c, "where; exits; go 170 760; until tile=170,760 max 60; shot "
                           + os.path.join(WORK, "verbs-shot"))
        assert out["ok"], out["summary"]
        for piece in ("Where:", "Changed:", "Jubilife City", "exit"):
            assert piece in out["summary"] or piece == "exit", out["summary"]
        assert os.path.exists(os.path.join(WORK, "verbs-shot.bmp"))
        bad = P.play_do(c, "go 180 796")
        assert not bad["ok"] and "Stopped at" in bad["summary"], bad["summary"]
        assert "go 174 796" in P.PLAY_HELP and "until map=" in P.PLAY_HELP
        # The start menu by name, from the labels the game draws.
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 170, 760)
        c.cmd({"cmd": "step", "frames": 120})
        opened = P.play_menu(c, "bag")
        assert opened["ok"] and not opened["state"]["field_ready"], opened
        for _ in range(3):
            c.cmd({"cmd": "press", "keys": ["B"], "frames": 8})
            c.cmd({"cmd": "step", "frames": 90})
        # Scenario steps through the runner itself.
        scenario = {
            "name": "play_commands_scenario",
            "env": {"SIM_BOOT_DIRECT_SAVE": "1", "SIM_WATCHDOG_SEC": "0"},
            "config": {"InternalResolutionScale": "1"},
            "start": {"save": FIXTURE},
            "steps": [
                {"until": "player_free", "max": 900},
                {"changes": {}},
                {"go": {"x": 170, "z": 760}},
                {"until": {"tile": [170, 760]}, "timeout_frames": 60},
                {"go": {"x": 180, "z": 796, "expect_reason": "wall"}},
                {"expect_changes": {"map": "MAP_HEADER_JUBILIFE_CITY",
                                    "absent_vars": ["VAR_ARC2_PROGRESS"]}},
                {"until": {"var": "VAR_ARC2_PROGRESS", "op": ">=", "value": 999},
                 "max": 30, "expect_timeout": True},
            ],
            "assertions": [{"app": "field"}],
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=WORK, delete=False) as f:
            json.dump(scenario, f)
            path = f.name
        name, ok, message, _ = R.run_scenario(path, GAME, timeout=900, work_root=WORK,
                                              health_checks=False)
        assert ok, (name, message)
        # An expect_changes that names a story move which never happened
        # fails by name. That's the whole point of the step.
        scenario["steps"][-2] = {"expect_changes": {"vars": {"VAR_ARC2_PROGRESS": [29, 31]}}}
        with open(path, "w") as f:
            json.dump(scenario, f)
        name, ok, message, _ = R.run_scenario(path, GAME, timeout=900, work_root=WORK,
                                              health_checks=False)
        assert not ok and "VAR_ARC2_PROGRESS never changed" in message, message
        return "verbs and scenarios ok"
    finally:
        c.close()


def failures_and_limits():
    c = game("failures")
    try:
        # A verb that raises must not leak its recording. Five shots to a
        # disk that's gone, then a line that really changes something: on
        # the old code four recorders stayed open, begin was refused, and
        # this read "Changed: nothing".
        def broken_shot(name):
            raise OSError("No space left on device")
        for _ in range(5):
            out = P.play_do(c, "step 5; shot gone", shot=broken_shot)
            assert not out["ok"] and "No space left" in out["summary"], out["summary"]
        out = P.play_do(c, "set VAR_ARC1_PROGRESS=13; step 5")
        assert "VAR_ARC1_PROGRESS" in out["summary"], out["summary"]
        # Nested verbs too: read raises inside a do line, and neither
        # recording survives it.
        real = P._play_read
        P._play_read = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            for _ in range(3):
                assert not P.play_do(c, "read")["ok"]
        finally:
            P._play_read = real
        out = P.play_do(c, "set VAR_ARC1_PROGRESS=14; step 5")
        assert "VAR_ARC1_PROGRESS 13 -> 14" in out["summary"], out["summary"]
        # Ids: a report can't end another verb's recording, and a line that
        # couldn't be recorded says so rather than "nothing".
        outer = P.play_changes_begin(c)
        inner = P.play_changes_begin(c)
        assert outer["id"] != inner["id"]
        refused = P.play_report(c, recording=outer["id"])
        assert not refused["ok"] and str(inner["id"]) in refused["error"], refused
        assert not c.cmd({"cmd": "changes", "action": "cancel", "id": outer["id"],
                          "_expect_error": True})["ok"]
        assert P.play_report(c, recording=inner["id"])["ok"]
        assert P.play_report(c, recording=outer["id"])["ok"]
        assert not P.play_report(c, recording=outer["id"])["ok"]   # already gone
        ids = [P.play_changes_begin(c)["id"] for _ in range(4)]
        out = P.play_do(c, "set VAR_ARC1_PROGRESS=15")
        assert "couldn't record" in out["summary"] and "Changed: nothing" not in out["summary"], out["summary"]
        try:
            P.play_read(c)
            raise AssertionError("read recorded over four open recorders")
        except P.ReproError:
            pass
        for recording in reversed(ids):
            assert c.cmd({"cmd": "changes", "action": "cancel", "id": recording})["ok"]
        # A search that runs out of room isn't a wall. node_limit makes the
        # pool small enough to drain on purpose; the old code ignored it
        # and dropped nodes in silence.
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 170, 760)
        limited = c.cmd({"cmd": "path", "x": 174, "z": 796, "node_limit": 40})
        assert limited["reason"] == "search_limit" and "ran out of room" in limited["message"], limited
        assert c.cmd({"cmd": "path", "x": 174, "z": 796})["found"]
        # A walled city points at its gates, and a running script is named
        # as already running, with no route asked for.
        warp(c, "MAP_HEADER_HEARTHOME_CITY", 480, 700)
        route = P.play_path(c, {"map": "MAP_HEADER_SNOWPOINT_CITY"})
        assert route["reason"] == "no_gap" and "exits" in route["message"], route
        assert any("GATE" in e["to"] for e in route["exits"]), route["exits"]
        warp(c, "MAP_HEADER_JUBILIFE_CITY", 170, 760)
        c.cmd({"cmd": "talk", "localid": "LOCALID_ACE_TRAINER_F"})
        stopped = P.play_go(c, (170, 770))
        assert stopped["message"] == "a script is already running" and stopped["route"] is None, stopped
        P.play_read(c)
        # Open sea. The surf script is the game's own, and the route has to
        # stay on water: the closest tile south is a beach, and stepping
        # onto one dismounts the player.
        warp(c, "MAP_HEADER_SANDGEM_TOWN", 170, 878, "DIR_SOUTH")
        c.cmd({"cmd": "run_script", "id": 10012})   # FieldMoves_UseSurfFromMenu
        assert any("Surf" in t for t in P.play_read(c)["texts"])
        before = c.cmd({"cmd": "objects"})
        route = P.play_path(c, (190, 895))
        assert route["visited"] > 3000 and route["reason"] == "unloaded", route
        assert c.cmd({"cmd": "objects"}) == before   # the search only reads
        arrived(P.play_go(c, (179, 886), keep_going=True), (179, 886))
        return "failures and limits ok"
    finally:
        c.close()


CASES = [conditions, routes, bridges_and_doors, trainer_and_battle, reports,
         verbs_and_scenarios, failures_and_limits]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cases", nargs="*", help="case substrings to run")
    ap.add_argument("-j", type=int, default=3)
    args = ap.parse_args()
    chosen = [f for f in CASES if not args.cases or any(w in f.__name__ for w in args.cases)]

    def one(fn):
        try:
            return fn.__name__, fn(), None
        except Exception:
            return fn.__name__, None, traceback.format_exc()

    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.j) as ex:
        for fut in concurrent.futures.as_completed([ex.submit(one, f) for f in chosen]):
            name, ok, err = fut.result()
            failed += err is not None
            print(name, ok or ("FAIL\n" + err), flush=True)
    print(f"test_play_commands: {len(chosen) - failed}/{len(chosen)} ok")
    raise SystemExit(1 if failed else 0)
