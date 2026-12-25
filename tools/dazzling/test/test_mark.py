#!/usr/bin/env python3
"""Mark this moment, end to end: the moments, the saves, and the proof.

    python3 tools/dazzling/test/test_mark.py --game build_linux_dev/main

The suite marks the field, a step in progress, a house, the Bag, a
script, a battle, a map change under its fade, the Distortion World
cutscene and the place after it, the title screen before any save is
loaded, and the first free moment of a new game. Every field mark is
opened again through mark.py and compared with the moment that was
marked. Replay has to reach the Bag and has to admit it when a battle a
debug command started does not come back from input alone.

The important check runs the same lockstep script twice, once with marks
and once without: state replies, screenshots, the random seed and the
save.bin a real save writes afterwards all have to be identical.

The follower needs follow_mon.narc, which a Linux build without the HGSS
archive does not have. The suite marks and reopens with the follower
asked for either way, and says plainly when the archive is absent rather
than claiming a check it did not run. --require-follower makes that fatal.
"""

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..")))
import debug_repl          # noqa: E402
import mark as mark_mod    # noqa: E402
import run as scenario_runner  # noqa: E402
from offline_session import open_session  # noqa: E402

GAME = None
WORK = None
OUT = None
CHECKS = []


def check(label, condition, detail=""):
    CHECKS.append((label, bool(condition), detail))
    print(f"{'PASS' if condition else 'FAIL'} {label}" + (f" - {detail}" if detail else ""))
    if not condition:
        raise AssertionError(f"{label}: {detail}")


def note(label, detail):
    print(f"NOTE {label} - {detail}")


def session(name, direct=True, **kwargs):
    kwargs.setdefault("env", {"SIM_WATCHDOG_SEC": "0"})
    kwargs.setdefault("config", {"InternalResolutionScale": "1"})
    return open_session(GAME, WORK, name, direct=direct, **kwargs)


def take(s, name, **extra):
    folder = os.path.join(OUT, name)
    shutil.rmtree(folder, ignore_errors=True)
    reply = s.cmd({"cmd": "mark", "dir": folder, "_expect_error": True, **extra})
    check(f"{name}: mark accepted", reply.get("ok"), str(reply))
    return mark_mod.read_mark(folder)


def load_png(path):
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    i, idat = 8, b""
    while i < len(data):
        n, kind = struct.unpack_from(">I4s", data, i)
        if kind == b"IHDR":
            w, h, depth, color = struct.unpack_from(">IIBB", data, i + 8)
        elif kind == b"IDAT":
            idat += data[i + 8:i + 8 + n]
        i += 12 + n
    assert depth == 8 and color in (2, 6), (depth, color)
    channels = 4 if color == 6 else 3
    raw = zlib.decompress(idat)
    stride, pos, prev, out = w * channels, 0, bytearray(w * channels), bytearray()
    for _ in range(h):
        kind = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        for x in range(stride):
            a = line[x - channels] if x >= channels else 0
            b = prev[x]
            c = prev[x - channels] if x >= channels else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += line
        prev = line
    if channels == 3:
        rgba = bytearray()
        for i in range(0, len(out), 3):
            rgba += out[i:i + 3] + b"\xff"
        out = rgba
    return w, h, bytes(out)


def picture_difference(a, b):
    """Mean and strong difference of 16-pixel blocks, at the best small shift.

    NPCs wander, backgrounds animate and a mid-step camera sits partway
    to a tile a save cannot hold, so pixel equality is the wrong question
    for a reopened mark. Blocks at a small shift still tell the same view
    (a few units) from another place (tens of units).
    """
    w, h, x = load_png(a)
    w2, h2, y = load_png(b)
    if (w, h) != (w2, h2):
        return 999.0, 1.0
    def blocks(pixels, dx=0, dy=0):
        out = []
        for by in range(32, h - 32, 16):
            for bx in range(32, w - 32, 16):
                totals, count = [0, 0, 0], 0
                for py in range(by + dy, by + dy + 16, 4):
                    for px in range(bx + dx, bx + dx + 16, 4):
                        i = (py * w + px) * 4
                        count += 1
                        for c in range(3):
                            totals[c] += pixels[i + c]
                out.append([v / count for v in totals])
        return out
    want = blocks(x)
    best = None
    for dy in range(-24, 25, 4):
        for dx in range(-24, 25, 4):
            got = blocks(y, dx, dy)
            diffs = [max(abs(p[c] - q[c]) for c in range(3)) for p, q in zip(want, got)]
            mean = sum(diffs) / len(diffs)
            if best is None or mean < best[0]:
                best = (mean, sum(d > 32 for d in diffs) / len(diffs))
    return best


def send(name, command):
    return debug_repl.socket_request(
        name, {"action": "command", "command": command}, 300)


def open_and_compare(label, mark, settle=300):
    """Open a field mark the way an agent would, then mark that place again."""
    name = f"marktest-{os.getpid()}-{label}"
    try:
        debug_repl.socket_request(name, {"action": "stop"}, 5)
    except Exception:
        pass
    _, report = mark_mod.open_session(mark, name=name, game=GAME)
    try:
        send(name, {"cmd": "step", "frames": settle})
        folder = os.path.join(OUT, label + "-reopened")
        shutil.rmtree(folder, ignore_errors=True)
        reply = send(name, {"cmd": "mark", "dir": folder})
        check(f"{label}: reopened session can mark", reply.get("ok"), str(reply))
        again = mark_mod.read_mark(folder)
    finally:
        debug_repl.socket_request(name, {"action": "stop"}, 10)
    want, got = mark["game"], again["game"]
    save, state = want["save"], got["state"]
    check(f"{label}: same map and place",
          (state["map"], state["player"]["x"], state["player"]["z"], state["player"]["dir"])
          == (save["map"], save["x"], save["z"], save["dir"]),
          f"{state['map']} {state['player']}")
    check(f"{label}: same party", state["party"] == save["party"])
    check(f"{label}: same story variables", state["vars"] == save["vars"],
          str({k: (save["vars"].get(k), state["vars"].get(k))
               for k in set(save["vars"]) | set(state["vars"])
               if save["vars"].get(k) != state["vars"].get(k)}))
    check(f"{label}: same flags", state["flags"] == save["flags"])
    mean, strong = picture_difference(os.path.join(mark["_dir"], "picture.png"),
                                      os.path.join(folder, "picture.png"))
    # NPCs wander and backgrounds animate from a fresh seed, so the check
    # is that it is plainly the same view, not that two animation phases
    # agree pixel for pixel. The house does agree exactly.
    check(f"{label}: same picture", mean < 10 and strong < 0.10,
          f"mean difference {mean:.3f}, {strong:.4%} of pixels differ strongly")
    return again, report


def expect_inexact(label, mark, app=None, detail=None):
    game = mark["game"]
    save = game["save"]
    check(f"{label}: not exact, and says so",
          save["present"] and not save["exact"] and save["frames_earlier"] > 0
          and "last moment the player could walk freely" in save["why"],
          str({k: save.get(k) for k in ("exact", "frames_earlier", "map", "x", "z", "taken")}))
    if app:
        check(f"{label}: application is {app}", game["app"] == app,
              f"{game['app']}/{game['app_detail']} busy={game['busy']}")
    if detail:
        check(f"{label}: named {detail}", game["app_detail"] == detail, str(game["app_detail"]))
    check(f"{label}: a real 512 KB save came along",
          os.path.getsize(os.path.join(mark["_dir"], "save.sav")) == 512 * 1024)


# --------------------------------------------------------------------- proof

def determinism_run(name, with_marks):
    folder = os.path.join(OUT, name)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder, exist_ok=True)
    states, shots = [], []
    with session(name) as s:
        s.boot()
        untouched = None

        def snap(label):
            nonlocal untouched
            states.append((label,
                           s.state(vars=["VAR_ARC1_PROGRESS"], flags=["FLAG_BAG_ACQUIRED"]),
                           s.cmd({"cmd": "state", "seed": True})))
            path = os.path.join(folder, label + ".bmp")
            s.screenshot(path)
            shots.append(hashlib.sha256(open(path, "rb").read()).hexdigest())
            if with_marks:
                if untouched is None:
                    untouched = (open(s.save_path, "rb").read(),
                                 open(s.save_path + ".bak", "rb").read()
                                 if os.path.exists(s.save_path + ".bak") else None)
                reply = s.cmd({"cmd": "mark", "dir": os.path.join(folder, "mark-" + label)})
                assert reply.get("ok"), reply
                now = (open(s.save_path, "rb").read(),
                       open(s.save_path + ".bak", "rb").read()
                       if os.path.exists(s.save_path + ".bak") else None)
                assert now == untouched, "a mark wrote save.bin or its backup"

        s.step(200)
        snap("field")
        s.press("DOWN", 40)
        s.step(40)
        snap("walked")
        s.cmd({"cmd": "talk", "object": 0, "_expect_error": True})
        s.step(90)
        snap("script")
        s.drive_script()
        spec = os.path.abspath(os.path.join(ROOT, "tools/battle/specs/visual_super_effective.json"))
        scenario_runner.start_battle_cmd(s.client, {"cmd": "start_battle", "spec_path": spec})
        s.step(400)
        snap("battle")
        s.cmd({"cmd": "win_current_battle", "_expect_error": True})
        for _ in range(200):
            st = s.state()
            if st.get("app") == "field" and st.get("field_ready"):
                break
            s.press("A", 6)
            s.step(30)
        snap("after")
        reply = s.cmd({"cmd": "save", "_expect_error": True})
        assert reply.get("ok"), reply
        return states, shots, open(s.save_path, "rb").read(), \
            open(s.save_path + ".bak", "rb").read()


def test_determinism():
    plain = determinism_run("det-plain", False)
    marked = determinism_run("det-marks", True)
    check("marks do not change state replies or the random seed", plain[0] == marked[0])
    check("marks do not change pictures", plain[1] == marked[1])
    check("a real save afterwards is byte-identical", plain[2] == marked[2],
          hashlib.sha256(marked[2]).hexdigest())
    check("its backup is byte-identical too", plain[3] == marked[3])

    # Stronger still: at a free moment, the mark's save is the very file
    # an in-game save writes on that frame.
    with session("same-save") as s:
        s.boot()
        s.step(200)
        s.press("DOWN", 40)
        s.step(40)
        mark = take(s, "same-save")
        s.cmd({"cmd": "save"})
        real = open(s.save_path, "rb").read()
        check("an exact mark's save equals an in-game save that frame",
              real == open(os.path.join(mark["_dir"], "save.sav"), "rb").read())


# ------------------------------------------------------------------- moments

def test_moments(require_follower=False):
    marks = {}
    with session("moments", env={"SIM_WATCHDOG_SEC": "0", "SIM_FX_FOLLOWER": "1"}) as s:
        s.boot()
        s.step(300)
        follower = s.cmd({"cmd": "follower_state"})
        marks["field"] = take(s, "field", note="standing in Jubilife")
        check("field: exact", marks["field"]["game"]["save"]["exact"])
        check("field: the note is in the folder",
              open(os.path.join(marks["field"]["_dir"], "note.txt")).read().strip()
              == "standing in Jubilife")
        if follower.get("available"):
            check("follower: active in the mark",
                  marks["field"]["game"]["state"]["follower"]["active"], str(follower))
        elif require_follower:
            check("follower: archive present", False, "follow_mon.narc is not in this build")
        else:
            note("follower", "follow_mon.narc is not in this build, so the follower was "
                             "asked for but could not appear; the Mac check has to run this")

        # A step in progress: the tile has changed, the sprite has not arrived.
        s.press("DOWN", 40)
        s.step(60)
        before = s.state()["player"]
        s.press("DOWN", 6)
        marks["midstep"] = take(s, "midstep")
        player = marks["midstep"]["game"]["state"]["player"]
        check("mid-step: caught between tiles",
              player["z"] != before["z"] and player["move_state"] != 0
              and "whole tiles" in marks["midstep"]["game"]["save"]["why"], str(player))
        s.step(60)

        # Input worth replaying: keys and the panel in the same minute.
        s.cmd({"cmd": "touch", "x": 120, "y": 80, "frames": 6})
        s.step(30)
        marks["input"] = take(s, "input")
        recorded = json.load(open(os.path.join(marks["input"]["_dir"], "input.json")))
        check("input: keys and touches by frame",
              any(e.get("keys") for e in recorded["frames"])
              and any(e.get("touch") for e in recorded["frames"])
              and recorded["frames"][-1]["frame"] == marks["input"]["frame"],
              f"{len(recorded['frames'])} frames")

        # A script with its dialogue on screen.
        s.cmd({"cmd": "talk", "object": 0, "_expect_error": True})
        s.step(90)
        marks["script"] = take(s, "script")
        expect_inexact("script", marks["script"], app="field")
        check("script: the script and its text are recorded",
              marks["script"]["game"]["state"]["script"]["id"] >= 0
              and marks["script"]["game"]["state"]["text"]["text"],
              str(marks["script"]["game"]["state"]["text"]))
        s.drive_script()

        # A battle a debug command started. Its save is the field before
        # it, and replaying input alone must not pretend otherwise.
        spec = os.path.abspath(os.path.join(ROOT, "tools/battle/specs/visual_super_effective.json"))
        scenario_runner.start_battle_cmd(s.client, {"cmd": "start_battle", "spec_path": spec})
        s.step(400)
        marks["battle"] = take(s, "battle")
        expect_inexact("battle", marks["battle"], app="battle", detail="battle")
        check("battle: the battlers are recorded",
              len(marks["battle"]["game"]["state"]["battle"]["battlers"]) >= 2)
        s.cmd({"cmd": "win_current_battle", "_expect_error": True})
        for _ in range(200):
            if s.state().get("field_ready"):
                break
            s.press("A", 6)
            s.step(30)

        # The Bag, reached with keys alone, so replay can get there too.
        s.press("X", 10)
        s.step(120)
        for _ in range(3):
            s.press("DOWN", 10)
            s.step(60)
        s.press("A", 10)
        s.step(240)
        marks["bag"] = take(s, "bag")
        expect_inexact("bag", marks["bag"], app="menu", detail="bag")
        s.press("B", 10)
        s.step(240)
        s.press("B", 10)
        s.step(240)
        s.wait_field()

        # Under the fade of a map change, then inside a house.
        s.cmd({"cmd": "warp", "map": "MAP_HEADER_TWINLEAF_TOWN", "x": 10, "z": 10,
               "dir": "DIR_SOUTH", "_expect_error": True})
        s.step(8)
        marks["fade"] = take(s, "fade")
        expect_inexact("fade", marks["fade"])
        check("fade: the save is the map the player left",
              marks["fade"]["game"]["save"]["map"] == "MAP_HEADER_JUBILIFE_CITY")
        s.wait_field()
        s.warp("MAP_HEADER_TWINLEAF_TOWN_PLAYER_HOUSE_1F", 6, 8)
        s.step(300)
        marks["house"] = take(s, "house")
        check("house: exact", marks["house"]["game"]["save"]["exact"])

        # The Distortion World cutscene, and the free place after it.
        s.warp("MAP_HEADER_DISTORTION_WORLD_1F", 20, 20)
        s.step(300)
        marks["cutscene"] = take(s, "cutscene")
        expect_inexact("cutscene", marks["cutscene"], app="field")
        check("cutscene: Cynthia's script is the one running",
              marks["cutscene"]["game"]["state"]["script"] is not None
              and marks["cutscene"]["game"]["state"]["text"]["text"],
              str(marks["cutscene"]["game"]["state"]["text"]))
        check("cutscene: its save already stands in the Distortion World",
              marks["cutscene"]["game"]["save"]["map"] == "MAP_HEADER_DISTORTION_WORLD_1F")
        s.drive_script(label="distortion world")
        s.step(300)
        marks["dw"] = take(s, "dw")
        check("distortion world: exact", marks["dw"]["game"]["save"]["exact"])

        # Two marks in one second, in the usual folder beside the save.
        first = s.cmd({"cmd": "mark", "_expect_error": True})
        second = s.cmd({"cmd": "mark", "_expect_error": True})
        check("two marks in one second are two folders",
              first.get("ok") and second.get("ok") and first["dir"] != second["dir"]
              and os.path.isfile(os.path.join(second["dir"], "mark.json")),
              f"{first.get('dir')} and {second.get('dir')}")
        check("the usual folder is marks/ beside the save",
              os.path.dirname(first["dir"]) == os.path.join(os.path.dirname(s.save_path), "marks"))

        # A folder that cannot be written leaves nothing behind.
        blocked = os.path.join(OUT, "blocked")
        os.makedirs(blocked, exist_ok=True)
        os.chmod(blocked, 0o500)
        try:
            reply = s.cmd({"cmd": "mark", "dir": os.path.join(blocked, "nope"),
                           "_expect_error": True})
            check("unwritable folder: a clear refusal",
                  not reply.get("ok") and "could not" in reply.get("error", ""), str(reply))
            check("unwritable folder: no half-made folder", os.listdir(blocked) == [])
        finally:
            os.chmod(blocked, 0o700)
        reply = s.cmd({"cmd": "mark", "dir": marks["field"]["_dir"], "_expect_error": True})
        check("an existing mark is never overwritten",
              not reply.get("ok") and "never overwrites" in reply.get("error", ""), str(reply))

    for label in ("field", "midstep", "house", "dw"):
        open_and_compare(label, marks[label])

    # Replay reaches the Bag, because keys took the player there.
    name = f"marktest-{os.getpid()}-replay"
    _, report = mark_mod.open_session(marks["bag"], name=name, game=GAME, replay=True)
    try:
        check("replay: the Bag comes back from input alone",
              "It ended in the same place." in report and "application: same" in report, report)
    finally:
        debug_repl.socket_request(name, {"action": "stop"}, 10)

    # It admits the battle does not, because no input started that battle.
    name = f"marktest-{os.getpid()}-drift"
    _, report = mark_mod.open_session(marks["battle"], name=name, game=GAME, replay=True)
    try:
        check("replay: drift is reported, not hidden",
              "did not end in quite the same place" in report and "DIFFERENT" in report, report)
    finally:
        debug_repl.socket_request(name, {"action": "stop"}, 10)
    return marks


def test_interactive_path():
    # SIM_DEBUG_MARK_FRAME is the key press without a keyboard: the request
    # lands before the GUI draws, the worker writes while play continues,
    # and a toast follows. A second mark half a second later must not carry
    # the first one's toast or the fast-forward badge in its picture.
    with session("key", env={"SIM_WATCHDOG_SEC": "0", "SIM_DEBUG_MARK_FRAME": "400,430"}) as s:
        s.boot()
        s.step(500)
        root = os.path.join(os.path.dirname(s.save_path), "marks")
        folders = sorted(f for f in os.listdir(root) if not f.startswith("."))
        check("key path: both marks landed beside the save", len(folders) == 2, str(folders))
        marks = [mark_mod.read_mark(os.path.join(root, f)) for f in folders]
        check("key path: at the frames asked for",
              [m["frame"] for m in marks] == [400, 430], str([m["frame"] for m in marks]))
        shot = os.path.join(OUT, "key-after.bmp")
        s.screenshot(shot)
        def dark(pixels, w, channels):
            return sum(1 for py in range(60) for px in range(180, w)
                       if max(pixels[(py * w + px) * channels:(py * w + px) * channels + 3]) < 40)
        w, _, pixels = load_png(os.path.join(marks[1]["_dir"], "picture.png"))
        w2, _, bmp = scenario_runner.load_bmp(shot)
        check("key path: no toast or badge in the picture",
              dark(pixels, w, 4) * 3 < dark(bmp, w2, 3),
              f"{dark(pixels, w, 4)} dark pixels up top, against {dark(bmp, w2, 3)} in a screenshot")


def test_title_and_new_game():
    with session("newgame", direct=False) as s:
        s.step(900)
        title = take(s, "title")
        check("title: a mark without a save still works",
              not title["game"]["save"]["present"]
              and os.path.isfile(os.path.join(title["_dir"], "picture.png"))
              and not os.path.exists(os.path.join(title["_dir"], "save.sav"))
              and title["game"]["state"]["party"] is None,
              str(title["game"]["save"]))
        check("title: named as the opening or title, not a menu",
              title["game"]["app"] == "other"
              and title["game"]["app_detail"] in ("title", "opening_cutscene", "main_menu"),
              str(title["game"]["app_detail"]))
        for _ in range(400):
            st = s.state()
            if st.get("app") == "field" and st.get("field_ready"):
                break
            s.press("A", 10)
            s.step(120)
        else:
            check("new game: reaches the field", False, str(s.state()))
        s.step(300)
        fresh = take(s, "newgame")
    check("new game: the first free moment saves exactly",
          fresh["game"]["save"]["exact"] and fresh["game"]["save_data"]["is_new_game"],
          str(fresh["game"]["save"]))
    open_and_compare("newgame", fresh)
    return title, fresh


def test_turned_off_and_tools(marks):
    with session("off", config={"InternalResolutionScale": "1", "MarkMoments": "false"}) as s:
        s.boot()
        s.step(120)
        reply = s.cmd({"cmd": "mark", "dir": os.path.join(OUT, "off"), "_expect_error": True})
        check("MarkMoments=false turns it off completely",
              not reply.get("ok") and "turned off" in reply.get("error", "")
              and not os.path.exists(os.path.join(OUT, "off")), str(reply))

    # The command line an agent really uses.
    folder = os.path.join(OUT, "library")
    os.makedirs(folder, exist_ok=True)
    for label, stamp in (("field", "2026-12-25_10-00-00"), ("bag", "2026-12-25_11-00-00")):
        shutil.copytree(marks[label]["_dir"], os.path.join(folder, stamp), dirs_exist_ok=True)
    def cli(*args):
        proc = subprocess.run([sys.executable, os.path.join(HERE, "..", "mark.py"),
                               "--dir", folder, *args], text=True, capture_output=True)
        return proc
    listed = cli("list")
    lines = [l for l in listed.stdout.splitlines() if l.strip()]
    check("mark.py list: newest first, one line each",
          listed.returncode == 0 and len(lines) == 2 and "bag" in lines[0], listed.stdout)
    shown = cli("show", "10-00")
    check("mark.py show: a date names a mark",
          shown.returncode == 0 and "standing in Jubilife" in shown.stdout, shown.stdout)
    check("mark.py: last means the newest",
          mark_mod.resolve("last", folder)["_dir"].endswith("11-00-00"))
    ambiguous = cli("show", "2026-12-25")
    check("mark.py: an ambiguous date says what matched",
          ambiguous.returncode == 1 and "matches 2 marks" in ambiguous.stderr, ambiguous.stderr)

    # ReproSession starts from a mark too.
    from repro_lib import ReproSession
    build = os.path.dirname(os.path.abspath(GAME))
    with ReproSession(build_dir=build, mark=marks["house"]["_dir"],
                      extra_env={"SIM_WATCHDOG_SEC": "0"}) as repro:
        st = repro.boot_to_field()
        check("ReproSession(mark=...): stands in the house",
              st["map"] == "MAP_HEADER_TWINLEAF_TOWN_PLAYER_HOUSE_1F"
              and (st["player"]["x"], st["player"]["z"]) == (6, 8), str(st.get("player")))


def main():
    global GAME, WORK, OUT
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev", "main"))
    parser.add_argument("--out", help="keep the marks here instead of a temporary folder")
    parser.add_argument("--require-follower", action="store_true")
    parser.add_argument("--skip-new-game", action="store_true",
                        help="the new game is the long part; the full run does not skip it")
    args = parser.parse_args()
    GAME = os.path.abspath(args.game)
    root = os.path.abspath(args.out) if args.out else tempfile.mkdtemp(prefix="dz-mark-test-")
    WORK, OUT = os.path.join(root, "work"), os.path.join(root, "marks")
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    test_determinism()
    marks = test_moments(args.require_follower)
    test_interactive_path()
    if not args.skip_new_game:
        test_title_and_new_game()
    test_turned_off_and_tools(marks)
    timings = [m["timing_ms"] for m in marks.values()]
    print(f"\n{len(CHECKS)} checks passed. Marks are in {OUT}")
    print("game thread per mark: " + ", ".join(
        f"{t['game_thread_total']:.2f} ms (readback {t['picture_readback']:.2f}, "
        f"snapshot {t['free_snapshot']:.2f})" for t in timings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
