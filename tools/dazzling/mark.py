#!/usr/bin/env python3
"""Open the moments the player marked in Dazzling Platinum.

The player presses Cmd+B, F9 or "Mark This Moment" and keeps playing; the
game leaves a folder in marks/ beside the save file with the picture, a
loadable save, the state, the last minute of input and the log. This tool
lists those folders and puts an agent back where the player stood:

    python3 tools/dazzling/mark.py list
    python3 tools/dazzling/mark.py show last
    python3 tools/dazzling/mark.py open last            # headless session
    python3 tools/dazzling/mark.py open last --replay   # and feed the input back
    python3 tools/dazzling/mark.py open last --window   # the real window, on a copy
    python3 tools/dazzling/mark.py fetch --issue 42     # download from a GitHub Issue
    python3 tools/dazzling/mark.py open --issue 42 --replay

A mark is named by its folder, by a date or part of one ("2026-12-25",
"13-15"), by "last", or by --issue <N> for a Rage Shake GitHub Issue. Headless
sessions are the persistent sessions of debug_repl.py, so every debug_repl
command works on them afterwards. Nothing here touches the player's own save:
sessions run on a copy.
"""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import debug_repl  # noqa: E402 - sibling module

CHEATS = ("WalkThroughWalls", "DisableRandomEncounters", "RunFromTrainerBattles")
BUILD_DIRS = ("build_linux_dev", "build_macos", "build_macos_release", "build_linux_release",
              "build_linux", "build_windows", "build_win64")
DEFAULT_GITHUB_REPO = "Sbr2251/dazzlingPlatinum"
DEFAULT_RELEASE_TAG = "playtest-marks"
MAX_EXTRACT_BYTES = 64 * 1024 * 1024

_ASSET_MARKER_RE = re.compile(r"<!--\s*rage-shake-asset:\s*([^\s<>]+?)\s*-->", re.IGNORECASE)
_ASSET_URL_RE = re.compile(
    r"https://github\.com/[^/\s)]+/[^/\s)]+/releases/download/([^/\s)]+)/([^/\s)\"'<>]+\.zip)"
)
_SAFE_ASSET_RE = re.compile(r"^[A-Za-z0-9._-]+\.zip$")
_GH_REMOTE_RE = re.compile(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$")


class MarkError(RuntimeError):
    pass


def default_marks_dir():
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Dazzling Platinum/marks")
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        return os.path.join(os.environ["APPDATA"], "Dazzling Platinum", "marks")
    return os.path.join(ROOT, "marks")


def read_mark(folder):
    path = os.path.join(folder, "mark.json")
    try:
        with open(path, encoding="utf-8") as f:
            mark = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        raise MarkError(f"{path} is not a readable mark: {exc}") from exc
    if mark.get("format") != 1:
        raise MarkError(f"{path} has format {mark.get('format')!r}; this tool reads format 1")
    mark["_dir"] = os.path.abspath(folder)
    note = os.path.join(folder, "note.txt")
    mark["_note"] = open(note, encoding="utf-8", errors="replace").read().strip() \
        if os.path.exists(note) else ""
    return mark


def list_marks(marks_dir):
    if not os.path.isdir(marks_dir):
        return []
    marks = []
    for name in os.listdir(marks_dir):
        folder = os.path.join(marks_dir, name)
        if name.startswith(".") or not os.path.isfile(os.path.join(folder, "mark.json")):
            continue
        try:
            marks.append(read_mark(folder))
        except MarkError:
            continue
    return sorted(marks, key=lambda m: (m.get("created", ""), m["_dir"]), reverse=True)


def resolve(name, marks_dir=None):
    """A mark by folder, by date (or part of one), or "last"."""
    if os.path.isfile(os.path.join(os.path.expanduser(name), "mark.json")):
        return read_mark(os.path.expanduser(name))
    marks_dir = marks_dir or default_marks_dir()
    marks = list_marks(marks_dir)
    if not marks:
        raise MarkError(f"no marks in {marks_dir}. Play the game and press Cmd+B or F9, "
                        "or pass --dir with the folder the marks are in.")
    if name == "last":
        return marks[0]
    exact = [m for m in marks if os.path.basename(m["_dir"]) == name]
    if exact:
        return exact[0]
    matches = [m for m in marks if name in os.path.basename(m["_dir"])
               or name in str(m.get("created", ""))]
    if len(matches) == 1:
        return matches[0]
    if matches:
        names = ", ".join(os.path.basename(m["_dir"]) for m in matches[:6])
        raise MarkError(f"{name!r} matches {len(matches)} marks ({names}); say more of the date")
    closest = ", ".join(os.path.basename(m["_dir"]) for m in marks[:3])
    raise MarkError(f"no mark called {name!r} in {marks_dir}. The newest are: {closest}")


def where(mark):
    game = mark.get("game") or {}
    state = game.get("state") or {}
    player = state.get("player")
    detail = game.get("app_detail")
    if state.get("map") and player:
        text = f"{state['map']} ({player['x']}, {player['z']})"
    else:
        text = str(detail or game.get("app") or "unknown")
    if detail and state.get("map"):
        text += f", {detail}"
    elif game.get("app") in ("battle", "menu"):
        text += f", {game['app']}"
    return text


def exactness(mark):
    save = (mark.get("game") or {}).get("save") or {}
    if not save.get("present"):
        return "no save"
    if save.get("exact"):
        return "exact"
    return f"save {save.get('frames_earlier', 0)} frames earlier"


def summary(mark):
    game = mark.get("game") or {}
    state = game.get("state") or {}
    save = game.get("save") or {}
    display = mark.get("display") or {}
    version = mark.get("version") or {}
    lines = [
        f"{os.path.basename(mark['_dir'])}  {mark.get('created', '')}  {where(mark)}",
        f"  {exactness(mark)}: {save.get('why', '')}",
    ]
    if save.get("present"):
        lines.append(f"  save.sav stands at {save['map']} ({save['x']}, {save['z']}) "
                     f"facing {save['dir']}, clock {save.get('clock')}")
    if mark.get("_note"):
        lines.append(f"  note: {mark['_note']}")
    script = state.get("script")
    if script:
        lines.append(f"  script {script['id']} at offset {script['offset']}"
                     + (", waiting on a message" if script.get("message_waiting") else ""))
    text = ((state.get("text") or {}).get("text") if isinstance(state.get("text"), dict) else None)
    if text:
        lines.append("  text on screen: " + " / ".join(text.splitlines()))
    battle = state.get("battle")
    if battle:
        battlers = ", ".join(f"{b['species']} Lv{b['level']} {b['hp']}/{b['max_hp']}"
                             for b in battle.get("battlers", []))
        lines.append(f"  battle turn {battle['turn']}"
                     + (", waiting for input" if battle.get("waiting") else "") + f": {battlers}")
    party = state.get("party")
    if party:
        lines.append("  party: " + ", ".join(
            f"{m['species']} Lv{m['level']} {m['hp']}/{m['max_hp']}" for m in party))
    lines.append(f"  clock {game.get('clock')}, {display.get('layout')} layout on the "
                 f"{display.get('renderer')} renderer, {version.get('platform')}, "
                 f"game {version.get('project_git')} / simulator {version.get('libntr_git')}")
    lines.append(f"  {len(state.get('vars') or {})} story variables and "
                 f"{len(state.get('flags') or [])} flags set, "
                 f"{(mark.get('input') or {}).get('frames', 0)} frames of input, "
                 f"files: {', '.join(mark.get('files') or [])}")
    lines.append(f"  folder: {mark['_dir']}")
    return "\n".join(lines)


# ------------------------------------------------------------------ opening

def find_game(game=None):
    if game:
        if not os.path.isfile(game):
            raise MarkError(f"game binary not found: {game}")
        return os.path.abspath(game)
    for name in BUILD_DIRS:
        for exe in ("main", "main.exe"):
            path = os.path.join(ROOT, name, exe)
            if os.path.isfile(path):
                return path
    raise MarkError("no game build found under " + ROOT + "; build one or pass --game")


def build_difference(mark, binary):
    """One line when this build is not the build that made the mark."""
    try:
        # An older binary does not know the flag and would simply start
        # the game, so only ask a binary that carries it.
        with open(binary, "rb") as f:
            if b"--mark-build-info" not in f.read():
                return "This build predates --mark-build-info, so its revisions could not be compared."
        proc = subprocess.run([binary, "--mark-build-info"], text=True,
                              capture_output=True, timeout=10)
        current = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        return f"This build's revisions could not be read ({exc}), so they were not compared."
    made = mark.get("version") or {}
    if (made.get("project_git"), made.get("libntr_git")) == \
            (current.get("project_git"), current.get("libntr_git")):
        return ""
    return (f"Build differs: the mark came from game {made.get('project_git')} / "
            f"simulator {made.get('libntr_git')}, and this build is game "
            f"{current.get('project_git')} / simulator {current.get('libntr_git')}; "
            "the picture or a replay can differ for that alone.")


def _ini_value(value):
    return "true" if value is True else "false" if value is False else str(value)


def write_configs(mark, folder, window=True):
    """The mark's own settings as the two ini files a run folder reads."""
    os.makedirs(folder, exist_ok=True)
    sim = dict(mark.get("sim_settings") or {})
    display = mark.get("display") or {}
    if window and display.get("window_size"):
        # The picture's own size, so a screenshot compares like with like.
        sim["WindowWidth"], sim["WindowHeight"] = display["window_size"]
    sim["FullScreen"] = False
    sim["MarkMoments"] = True
    sim_path = os.path.join(folder, "sim_config.ini")
    with open(sim_path, "w", encoding="utf-8") as f:
        f.write("[General]\n")
        for key, value in sim.items():
            f.write(f"{key}={_ini_value(value)}\n")
    project = dict((mark.get("game") or {}).get("project_settings") or {})
    prj_path = os.path.join(folder, "sim_config_prj.ini")
    with open(prj_path, "w", encoding="utf-8") as f:
        f.write("[General]\n")
        for key, value in project.items():
            if key not in CHEATS:
                f.write(f"{key}={_ini_value(value)}\n")
        f.write("\n[Cheats]\n")
        for key in CHEATS:
            if key in project:
                f.write(f"{key}={_ini_value(project[key])}\n")
    return sim_path, prj_path


def session_env(mark, renderer=None):
    """Environment that asks a headless run for the picture the player saw.

    Headless runs keep the app's effects off unless a test asks, so an
    interactive mark needs the asking done for it. What the mark recorded
    wins over everything guessed here.
    """
    game = mark.get("game") or {}
    effective = game.get("effective") or {}
    project = game.get("project_settings") or {}
    env = {}
    if not (mark.get("version") or {}).get("headless"):
        env["SIM_HEADLESS_INTERACTIVE_FX"] = "1"
        env["SIM_FX_BATTLEHUD"] = "1" if project.get("BattleHud") else "0"
        env["SIM_FX_HUDHD"] = "1" if project.get("BattleHudStyle") == "hd" else "0"
        env["SIM_FX_BDSP_SIZING"] = "1" if project.get("BattleSpriteSizing") == "height" else "0"
        if project.get("OverworldCinematics"):
            env["SIM_FX_CINE"] = "1"
    for key, name in (("follower", "SIM_FX_FOLLOWER"), ("gen5_field_camera", "SIM_FX_GEN5_CAMERA"),
                      ("remastered_graphics", "SIM_FX_REMASTER")):
        if key in effective:
            env[name] = "1" if effective[key] else "0"
    if effective.get("battle_fast_pacing"):
        env["SIM_TEST_BATTLE_FAST_PACING"] = "1"
    display = mark.get("display") or {}
    if display.get("renderer"):
        env["SIM_RENDERER"] = display["renderer"]
    if "g2_gpu" in display:
        env["SIM_G2_GPU"] = "1" if display["g2_gpu"] else "0"
    env.update(mark.get("env") or {})
    if renderer:
        env["SIM_RENDERER"] = renderer
    env["SIM_WATCHDOG_SEC"] = os.environ.get("SIM_WATCHDOG_SEC", "0")
    return env


def _send(name, command, timeout=300):
    reply = debug_repl.socket_request(
        name, {"action": "command", "command": command}, timeout)
    if not reply.get("ok", True) and command.get("cmd") not in ("warp",):
        raise MarkError(f"the game refused {command}: {reply.get('error', reply)}")
    return reply


def wait_for_field(name, budget=7200):
    waited = 0
    state = _send(name, {"cmd": "state"})
    while waited < budget:
        if state.get("app") == "field" and state.get("field_ready"):
            return state, True
        if state.get("app") == "field" and state.get("player") and waited > 1200:
            return state, False     # a script owns the field; say so, do not drive it
        _send(name, {"cmd": "step", "frames": 20})
        waited += 20
        state = _send(name, {"cmd": "state"})
    return state, False


def open_session(mark, name=None, game=None, renderer=None, replay=False):
    """Start a persistent headless session at the mark. Returns (name, report)."""
    save = (mark.get("game") or {}).get("save") or {}
    name = name or "mark-" + "".join(
        c if c.isalnum() or c in "_-" else "-" for c in os.path.basename(mark["_dir"]))
    sock, pid_path, log_path, work = debug_repl.paths(name)
    if os.path.exists(pid_path):
        try:
            pid = int(open(pid_path).read())
        except (OSError, ValueError):
            pid = -1
        if debug_repl.alive(pid):
            raise MarkError(f"a session called {name} is already running. Stop it with "
                            f"`debug_repl.py stop {name}`, or pass --name.")
    config_dir = tempfile.mkdtemp(prefix="dz-mark-config-")
    try:
        sim_config, prj_config = write_configs(mark, config_dir)
        binary = find_game(game)
        argv = [sys.executable, os.path.join(HERE, "debug_repl.py"), "start", name,
                "--game", binary, "--fast-boot", "--timeout", "120",
                "--rtc", str(save.get("clock") or (mark.get("game") or {}).get("clock")),
                "--sim-config", sim_config, "--prj-config", prj_config]
        save_path = os.path.join(mark["_dir"], "save.sav")
        if save.get("present") and os.path.isfile(save_path):
            argv += ["--save", save_path]   # prepare_work copies it; the mark is never written
        env = dict(os.environ)
        env.update(session_env(mark, renderer))
        proc = subprocess.run(argv, env=env, text=True, capture_output=True)
        if proc.returncode != 0:
            raise MarkError(f"the session did not start: {proc.stderr.strip() or proc.stdout.strip()}")
    finally:
        shutil.rmtree(config_dir, ignore_errors=True)
    report = [f"Session {name} is open at {where(mark)}."]
    difference = build_difference(mark, binary)
    if difference:
        report.append(difference)
    if save.get("present"):
        state, ready = wait_for_field(name)
        player = state.get("player") or {}
        report.append(
            f"It stands at {state.get('map')} ({player.get('x')}, {player.get('z')}) "
            f"facing {player.get('dir')}, with the mark's clock, layout and settings"
            + ("." if ready else ", but a script or task owns the field, so nothing was driven for you."))
        if not save.get("exact"):
            report.append(f"The save is not the picture: {save.get('why')}. "
                          + ("" if replay else "Add --replay to feed the recorded input back."))
    else:
        report.append("The mark has no save, so the session booted fresh; the picture and "
                      "mark.json are the evidence here.")
    if replay:
        report += replay_mark(mark, name)
    report.append(
        "Next: `python3 tools/dazzling/debug_repl.py send {n} '{{\"cmd\":\"state\"}}'`, "
        "`... shot {n} /tmp/shot.png`, and `... stop {n}` when you are done. "
        "The player's picture is {p}.".format(n=name, p=os.path.join(mark["_dir"], "picture.png")))
    return name, "\n".join(report)


def replay_mark(mark, name):
    save = (mark.get("game") or {}).get("save") or {}
    if not save.get("present"):
        return ["Replay: nothing to replay from, because the mark has no save."]
    if save.get("exact"):
        return ["Replay: the save is the marked frame, so there is no input to feed back."]
    with open(os.path.join(mark["_dir"], "input.json"), encoding="utf-8") as f:
        recorded = json.load(f)
    save_frame = save["frame"]
    first_frame = recorded.get("first_frame", 0)
    frames = [e for e in recorded.get("frames", [])
              if save_frame < e["frame"] <= mark["frame"]]
    if not frames:
        return [f"Replay: the input ring no longer reaches frame {save_frame} "
                f"(it starts at {recorded.get('first_frame')}), so the moment cannot be replayed."]
    trimmed = first_frame > save_frame + 1
    skipped_main = sum(1 for e in frames if e.get("main_touch"))
    # Runs of the same keys go as one command. A touch frame always goes
    # alone, because the protocol pulses a long touch and the recording
    # already says which frames the panel was really down.
    i = 0
    while i < len(frames):
        entry = frames[i]
        keys, touch = entry.get("keys") or [], entry.get("touch")
        if touch:
            if keys:
                _send(name, {"cmd": "press", "keys": keys, "frames": 1,
                             "touch": True, "touch_x": touch[0], "touch_y": touch[1]})
            else:
                _send(name, {"cmd": "touch", "x": touch[0], "y": touch[1], "frames": 1})
            i += 1
            continue
        j = i
        while j < len(frames) and not frames[j].get("touch") \
                and (frames[j].get("keys") or []) == keys and j - i < 600:
            j += 1
        if keys:
            _send(name, {"cmd": "press", "keys": keys, "frames": j - i})
        else:
            _send(name, {"cmd": "step", "frames": j - i})
        i = j
    # Mark the replayed moment and compare the two marks, so the answer
    # comes from the same code that described the original.
    folder = os.path.join(tempfile.gettempdir(), f"dz-mark-replay-{name}")
    shutil.rmtree(folder, ignore_errors=True)
    _send(name, {"cmd": "mark", "dir": folder})
    got = read_mark(folder)
    lines = [f"Replay: fed {len(frames)} recorded frames back "
             f"({frames[0]['frame']} to {frames[-1]['frame']})."]
    if trimmed:
        missing = first_frame - (save_frame + 1)
        lines.append(f"  Warning: the 60s input ring wrapped past save frame {save_frame} "
                     f"(first recorded frame is {first_frame}); {missing} early frames were "
                     "trimmed and could not be replayed.")
    if skipped_main:
        lines.append(f"  {skipped_main} main-screen clicks were not replayed; the lockstep "
                     "protocol cannot inject those yet.")
    lines += compare(mark, got)
    lines.append(f"  The replayed moment is marked in {folder}, picture included.")
    return lines


def compare(want, got):
    """Say honestly what matched. Random numbers may make a replay drift."""
    w, g = want.get("game") or {}, got.get("game") or {}
    ws, gs = w.get("state") or {}, g.get("state") or {}
    checks = []
    def check(label, a, b):
        checks.append((label, a, b, a == b))
    check("application", (w.get("app"), w.get("app_detail")), (g.get("app"), g.get("app_detail")))
    check("map", ws.get("map"), gs.get("map"))
    wp, gp = ws.get("player") or {}, gs.get("player") or {}
    check("place", (wp.get("x"), wp.get("z"), wp.get("dir")),
          (gp.get("x"), gp.get("z"), gp.get("dir")))
    check("script", (ws.get("script") or {}).get("id"), (gs.get("script") or {}).get("id"))
    if ws.get("battle") or gs.get("battle"):
        def battle(s):
            b = s.get("battle") or {}
            return (b.get("turn"), [(x["species"], x["hp"]) for x in b.get("battlers", [])])
        check("battle", battle(ws), battle(gs))
    check("party", [(m["species"], m["level"], m["hp"]) for m in (ws.get("party") or [])],
          [(m["species"], m["level"], m["hp"]) for m in (gs.get("party") or [])])
    lines = []
    for label, a, b, ok in checks:
        lines.append(f"  {label}: {'same' if ok else 'DIFFERENT'}"
                     + ("" if ok else f" - marked {a!r}, replayed {b!r}"))
    if all(ok for *_, ok in checks):
        lines.insert(0, "  It ended in the same place.")
    else:
        lines.insert(0, "  It did not end in quite the same place, which is expected when "
                        "random numbers or a click the protocol cannot inject were involved.")
    return lines


def open_window(mark, game=None):
    """The real app window on a copy of the save, never the player's own."""
    save = (mark.get("game") or {}).get("save") or {}
    binary = find_game(game)
    build = os.path.dirname(binary)
    folder = os.path.join(tempfile.gettempdir(),
                          "dz-mark-window-" + os.path.basename(mark["_dir"]))
    if os.path.isdir(folder):
        raise MarkError(f"{folder} already exists; close that copy and remove the folder first")
    os.makedirs(folder)
    for entry in os.listdir(build):
        if entry in debug_repl.SKIP or entry == "firmware.bin" \
                or entry.startswith(("meson-", "save.bin")) \
                or entry.endswith((".p", ".log", ".app")):
            continue
        os.symlink(os.path.join(build, entry), os.path.join(folder, entry))
    firmware = os.path.join(build, "firmware.bin")
    if os.path.isfile(firmware):
        shutil.copyfile(firmware, os.path.join(folder, "firmware.bin"))
    write_configs(mark, folder)
    env = dict(os.environ)
    for key in list(env):
        if key.startswith(("SIM_HEADLESS", "SIM_CONTROL", "SDL_MAC_BACKGROUND")):
            del env[key]
    save_path = os.path.join(folder, "save.bin")
    if save.get("present"):
        shutil.copyfile(os.path.join(mark["_dir"], "save.sav"), save_path)
    display = mark.get("display") or {}
    if display.get("renderer"):
        env["SIM_RENDERER"] = display["renderer"]
    if "g2_gpu" in display:
        env["SIM_G2_GPU"] = "1" if display["g2_gpu"] else "0"
    env.update(mark.get("env") or {})
    env.update({"SIM_SAVE_PATH": save_path, "SIM_WRITABLE_DIR": folder,
                "SIM_BOOT_DIRECT_SAVE": "1",
                "SIM_FIXED_RTC": str(save.get("clock") or (mark.get("game") or {}).get("clock"))})
    with open(os.path.join(folder, "log.txt"), "ab") as log:
        proc = subprocess.Popen([os.path.join(folder, os.path.basename(binary))], cwd=folder,
                                env=env, stdout=log, stderr=log, start_new_session=True)
    place = f"{save['map']} ({save['x']}, {save['z']})" if save.get("present") else "a fresh boot"
    difference = build_difference(mark, binary)
    return (f"The game window is open on a copy of the mark (pid {proc.pid}, {folder}).\n"
            + (difference + "\n" if difference else "")
            + f"It stands at {place} with the mark's "
            "clock and settings. Saving there writes only that copy; the player's save and the "
            f"mark itself are untouched. Remove {folder} when you are done.")


# ------------------------------------------------------------ GitHub Issues

def default_issue_cache_dir():
    override = os.environ.get("DZ_MARK_CACHE_DIR")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.expanduser("~/.cache/dazzling-platinum/issue-marks")


def resolve_repo(repo=None):
    if repo:
        return repo.strip()
    try:
        proc = subprocess.run(
            ["git", "-C", ROOT, "remote", "get-url", "origin"],
            text=True, capture_output=True, timeout=5,
        )
        if proc.returncode == 0:
            match = _GH_REMOTE_RE.search(proc.stdout.strip())
            if match:
                return match.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    return DEFAULT_GITHUB_REPO


def _validate_asset_name(name):
    name = (name or "").strip()
    if not name or "/" in name or "\\" in name or ".." in name or not _SAFE_ASSET_RE.match(name):
        raise MarkError(f"unsafe or invalid mark asset filename: {name!r}")
    return name


def parse_issue_asset(body):
    """Extract (asset_filename, optional_release_tag) from a Rage Shake issue body."""
    text = body or ""
    marker = _ASSET_MARKER_RE.search(text)
    if marker:
        return _validate_asset_name(marker.group(1)), None
    url_match = _ASSET_URL_RE.search(text)
    if url_match:
        tag = url_match.group(1).strip()
        asset = _validate_asset_name(url_match.group(2))
        return asset, tag or None
    raise MarkError(
        "issue body does not contain a <!-- rage-shake-asset: ...zip --> marker "
        "or a GitHub release .zip asset URL"
    )


def safe_extract_zip(zip_path, dest_dir, max_bytes=MAX_EXTRACT_BYTES):
    """Extract a mark ZIP into dest_dir while rejecting zip-slip, symlinks, and bombs."""
    os.makedirs(dest_dir, exist_ok=True)
    dest_real = os.path.realpath(dest_dir)
    total_bytes = 0
    try:
        zf_ctx = zipfile.ZipFile(zip_path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise MarkError(f"{zip_path} is not a valid ZIP archive: {exc}") from exc

    with zf_ctx as zf:
        for info in zf.infolist():
            mode = (info.external_attr >> 16) & 0o170000
            if stat.S_ISLNK(mode):
                raise MarkError(f"refusing to extract symlink entry from ZIP: {info.filename!r}")
            raw_name = info.filename
            if not raw_name:
                continue
            if raw_name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", raw_name):
                raise MarkError(f"refusing absolute path in ZIP: {raw_name!r}")
            parts = [p for p in re.split(r"[/\\]+", raw_name) if p and p != "."]
            if any(p == ".." for p in parts):
                raise MarkError(f"refusing path traversal in ZIP: {raw_name!r}")
            if not parts:
                continue
            target = os.path.realpath(os.path.join(dest_real, *parts))
            if os.path.commonpath([dest_real, target]) != dest_real:
                raise MarkError(f"ZIP entry escapes destination directory: {raw_name!r}")
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            parent = os.path.dirname(target)
            os.makedirs(parent, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise MarkError(
                            f"ZIP archive uncompressed size exceeds {max_bytes} byte limit"
                        )
                    dst.write(chunk)
    return dest_real


def _locate_extracted_mark_dir(staging_dir):
    if os.path.isfile(os.path.join(staging_dir, "mark.json")):
        return staging_dir
    entries = [
        e for e in os.listdir(staging_dir)
        if not e.startswith(".") and e != "__MACOSX"
    ]
    if len(entries) == 1:
        nested = os.path.join(staging_dir, entries[0])
        if os.path.isdir(nested) and os.path.isfile(os.path.join(nested, "mark.json")):
            return nested
    raise MarkError(f"extracted mark archive does not contain mark.json in {staging_dir}")


def fetch_issue_mark(issue, repo=None, release_tag=None, refresh=False, cache_root=None):
    """Download and safely extract a Rage Shake mark archive referenced by GitHub Issue #N."""
    try:
        issue_num = int(issue)
    except (TypeError, ValueError) as exc:
        raise MarkError(f"issue number must be an integer, got {issue!r}") from exc
    if issue_num <= 0:
        raise MarkError(f"issue number must be positive, got {issue_num}")

    cache_base = os.path.abspath(os.path.expanduser(cache_root or default_issue_cache_dir()))
    target_dir = os.path.join(cache_base, f"issue-{issue_num}")
    if not refresh and os.path.isfile(os.path.join(target_dir, "mark.json")):
        return read_mark(target_dir)

    repo_slug = resolve_repo(repo)
    try:
        view_proc = subprocess.run(
            ["gh", "issue", "view", str(issue_num), "--repo", repo_slug,
             "--json", "number,title,body,url"],
            text=True, capture_output=True, timeout=60,
        )
    except FileNotFoundError as exc:
        raise MarkError("GitHub CLI (`gh`) is required for --issue; install it and run `gh auth login`") from exc
    except subprocess.SubprocessError as exc:
        raise MarkError(f"failed to query GitHub issue #{issue_num}: {exc}") from exc

    if view_proc.returncode != 0:
        detail = view_proc.stderr.strip() or view_proc.stdout.strip()
        raise MarkError(f"`gh issue view {issue_num}` failed for {repo_slug}: {detail}")

    try:
        issue_data = json.loads(view_proc.stdout)
    except json.JSONDecodeError as exc:
        raise MarkError(f"unexpected JSON from `gh issue view {issue_num}`: {exc}") from exc

    asset_name, url_tag = parse_issue_asset(issue_data.get("body") or "")
    tag = release_tag or url_tag or DEFAULT_RELEASE_TAG

    os.makedirs(cache_base, exist_ok=True)
    tmp_dl = tempfile.mkdtemp(prefix=f".dl-issue-{issue_num}-", dir=cache_base)
    staging = tempfile.mkdtemp(prefix=f".extract-issue-{issue_num}-", dir=cache_base)
    try:
        try:
            dl_proc = subprocess.run(
                ["gh", "release", "download", tag, "--repo", repo_slug,
                 "-p", asset_name, "-D", tmp_dl],
                text=True, capture_output=True, timeout=180,
            )
        except subprocess.SubprocessError as exc:
            raise MarkError(f"failed to download release asset {asset_name}: {exc}") from exc
        if dl_proc.returncode != 0:
            detail = dl_proc.stderr.strip() or dl_proc.stdout.strip()
            raise MarkError(
                f"`gh release download {tag} -p {asset_name}` failed for {repo_slug}: {detail}"
            )
        zip_path = os.path.join(tmp_dl, asset_name)
        if not os.path.isfile(zip_path):
            raise MarkError(f"expected downloaded asset {asset_name} in {tmp_dl}, but it was not found")

        safe_extract_zip(zip_path, staging)
        mark_src = _locate_extracted_mark_dir(staging)

        if os.path.exists(target_dir):
            shutil.rmtree(target_dir)
        os.replace(mark_src, target_dir)
    finally:
        shutil.rmtree(tmp_dl, ignore_errors=True)
        shutil.rmtree(staging, ignore_errors=True)

    return read_mark(target_dir)


def _add_issue_args(subparser):
    subparser.add_argument("--issue", type=int, help="GitHub Issue number from Rage Shake")
    subparser.add_argument("--repo", help=f"GitHub repository (default: git origin or {DEFAULT_GITHUB_REPO})")
    subparser.add_argument("--release-tag", help=f"GitHub Release tag holding mark zips (default: {DEFAULT_RELEASE_TAG})")
    subparser.add_argument("--refresh", action="store_true", help="re-download the issue archive even if cached")


def _resolve_target(args, marks_dir):
    if getattr(args, "issue", None) is not None:
        if getattr(args, "mark", None):
            raise MarkError("pass either a local mark name or --issue <N>, not both")
        return fetch_issue_mark(
            args.issue,
            repo=args.repo,
            release_tag=args.release_tag,
            refresh=args.refresh,
        )
    if not getattr(args, "mark", None):
        raise MarkError("pass a mark name (e.g. 'last') or --issue <N>")
    return resolve(args.mark, marks_dir)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", help="the marks folder (the Mac's data folder by default)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="newest first, one line each")

    fetch = sub.add_parser("fetch", help="download and extract a mark from a GitHub Issue")
    fetch.add_argument("issue_pos", nargs="?", type=int, help="GitHub Issue number (or pass --issue)")
    _add_issue_args(fetch)

    show = sub.add_parser("show", help="a plain summary of one mark")
    show.add_argument("mark", nargs="?", help="local mark folder, date fragment, or 'last'")
    _add_issue_args(show)

    opening = sub.add_parser("open", help="stand where the player stood")
    opening.add_argument("mark", nargs="?", help="local mark folder, date fragment, or 'last'")
    _add_issue_args(opening)
    opening.add_argument("--window", action="store_true",
                         help="the real app window, on a copy of the save")
    opening.add_argument("--replay", action="store_true",
                         help="feed the recorded input since the save back, and say what matched")
    opening.add_argument("--name", help="session name for debug_repl.py")
    opening.add_argument("--game", help="game binary")
    opening.add_argument("--renderer", choices=("gl", "gpu"),
                         help="override the mark's renderer")
    args = parser.parse_args(argv)
    marks_dir = os.path.abspath(os.path.expanduser(args.dir)) if args.dir else default_marks_dir()
    try:
        if args.command == "list":
            marks = list_marks(marks_dir)
            if not marks:
                print(f"No marks in {marks_dir}. Play the game and press Cmd+B or F9.")
                return 0
            for mark in marks:
                note = f"  {mark['_note']}" if mark["_note"] else ""
                print(f"{mark.get('created', '')}  {where(mark)}  [{exactness(mark)}]{note}")
            return 0
        if args.command == "fetch":
            issue_num = args.issue if args.issue is not None else args.issue_pos
            if issue_num is None:
                raise MarkError("pass --issue <N> (e.g. `mark.py fetch --issue 42`)")
            mark = fetch_issue_mark(
                issue_num,
                repo=args.repo,
                release_tag=args.release_tag,
                refresh=args.refresh,
            )
            print(summary(mark))
            return 0
        mark = _resolve_target(args, marks_dir)
        if args.command == "show":
            print(summary(mark))
            return 0
        if args.window:
            if args.replay:
                raise MarkError("--replay drives a headless session; leave --window out")
            print(open_window(mark, args.game))
            return 0
        _, report = open_session(mark, args.name, args.game, args.renderer, args.replay)
        print(report)
        return 0
    except MarkError as exc:
        print(f"mark.py: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
