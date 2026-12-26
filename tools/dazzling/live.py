#!/usr/bin/env python3
"""Live reload for maps and cameras: edit, and see it in the running game.

    live.py run [--save FILE] [--map MAP_HEADER_X --at x,z]
        Build the data, then start the game window from the build folder
        with live reload on. The game plays on a copy of your save, never
        the save itself.
    live.py build
        Build only the map, camera, script and text data (never main), put
        it where the running game reads it, and tell the game.
    live.py watch
        Do that by itself whenever a source file changes, one line per
        reload: what changed, how long it took, and what the game answered.

Every command takes --build DIR; without it the tool finds the newest
build_macos*, build_linux* or build_win64* for this machine.

On a Mac, run starts the build folder's `main` directly rather than the
app bundle. The bundle holds its own copy of the game files under an
ad-hoc signature, and its launcher links those copies into Application
Support, so rewriting them from here would break the signature and still
leave the build folder stale. The build folder already has the same files
laid out next to main, which is exactly the layout a reload wants.
"""

import argparse
import csv
import difflib
import filecmp
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

# The files the game treats as one generation (src/port/live_reload.c).
# Their build targets come from platinum.us/filesys.csv, so a file that
# moves in the build doesn't need a second edit here.
RUNTIME_FILES = [
    "fielddata/land_data/land_data.narc",
    "fielddata/mapmatrix/map_matrix.narc",
    "fielddata/areadata/area_data.narc",
    "fielddata/areadata/area_build_model/area_build.narc",
    "fielddata/areadata/area_map_tex/map_tex_set.narc",
    "fielddata/areadata/area_build_model/areabm_texset.narc",
    "fielddata/build_model/build_model.narc",
    "fielddata/build_model/build_model_matshp.dat",
    "fielddata/camera_zones.dat",
    "data/arealight.narc",
    "data/fldtanime.narc",
    "arc/bm_anime.narc",
    "arc/bm_anime_list.narc",
    "fielddata/eventdata/zone_event.narc",
    "fielddata/encountdata/pl_enc_data.narc",
    "arc/encdata_ex.narc",
    "fielddata/mm_list/move_model_list.narc",
    "fielddata/script/scr_seq.narc",
    "msgdata/pl_msg.narc",
]

WATCH_TREES = ["res/field", "res/text", "generated"]
WATCH_FILES = ["src/overlay005/field_camera_zones.c", "include/constants/fieldmap.h"]

# Objects a dry run always wants, because headless_names regenerates on
# every build and these include it. They say nothing about C edits.
ALWAYS_STALE = ("headless_names", "gui_battlelab", "headless_battle", "headless_game",
                "headless_inspect", "headless_sound", "live_reload")


def fail(message):
    print("live.py: %s" % message, file=sys.stderr)
    return 1


def build_hints():
    system = platform.system()
    if system == "Darwin":
        return ["build_macos"], "tools/macos/build.sh"
    if system == "Windows" or os.environ.get("MSYSTEM"):
        return ["build_win64"], "tools/windows/build.sh (in the MSYS2 UCRT64 shell)"
    return ["build_linux"], "your Linux build (build_linux_dev or build_linux_release)"


def find_build(named):
    prefixes, hint = build_hints()
    if named:
        build = os.path.abspath(named if os.path.isabs(named) else os.path.join(ROOT, named))
        if not os.path.exists(os.path.join(build, "build.ninja")):
            return None, ("%s isn't a configured build folder (no build.ninja). "
                          "Build the game once with %s, then try again" % (build, hint))
        return build, None
    found = []
    for name in os.listdir(ROOT):
        path = os.path.join(ROOT, name)
        if any(name.startswith(p) for p in prefixes) \
                and os.path.exists(os.path.join(path, "build.ninja")):
            exe = executable(path)
            found.append((os.path.getmtime(exe) if exe else 0, name, path))
    if not found:
        return None, ("no %s* build exists here yet. Build the game once with %s; "
                      "after that this tool only rebuilds data" % (prefixes[0], hint))
    found.sort(reverse=True)
    return found[0][2], None


def executable(build):
    for name in ("main.exe", "main"):
        path = os.path.join(build, name)
        if os.path.isfile(path):
            return path
    return None


def ninja_env():
    env = dict(os.environ)
    if platform.system() == "Darwin" and os.path.isdir("/opt/homebrew"):
        # The same paths tools/macos/build.sh exports, so a data tool that
        # needs relinking finds its libraries.
        deps = env.get("DEPS", os.path.join(ROOT, "..", "pokeplatinum-macos-deps"))
        env.setdefault("LIBRARY_PATH", "/opt/homebrew/lib:%s/prefix/lib" % deps)
        env.setdefault("CPATH", "/opt/homebrew/include:%s/prefix/include" % deps)
    env.setdefault("PYTHONUTF8", "1")
    return env


def data_targets():
    """(build target, runtime path) for every file in the generation."""
    wanted = set(RUNTIME_FILES)
    rows = []
    with open(os.path.join(ROOT, "platinum.us/filesys.csv"), newline="") as stream:
        for row in csv.DictReader(stream):
            target = row["Target File"].lstrip("/").replace("\\", "/")
            if target in wanted:
                rows.append((row["Source File"].replace("\\", "/"), target))
                wanted.discard(target)
    if wanted:
        raise RuntimeError("platinum.us/filesys.csv doesn't lay out %s" % ", ".join(sorted(wanted)))
    return rows


def explain_failure(output, what):
    """The lines a person needs, with file and line, not the whole build."""
    lines = output.splitlines()
    keep = []
    for line in lines:
        if re.search(r"(error|Error|ERROR|FAILED|failed|Exception|Traceback|"
                     r"\.(c|h|s|json|py|csv|txt|inc):\d+|ninja: build stopped)", line):
            if line.strip() and line not in keep:
                keep.append(line)
    if not keep:
        keep = [l for l in lines if l.strip()][-15:]
    print("live.py: %s didn't build. The game still has the previous data." % what,
          file=sys.stderr)
    for line in keep[:40]:
        print("  %s" % line, file=sys.stderr)
    if len(keep) > 40:
        print("  ... and %d more lines; run ninja -C <build> yourself for all of it"
              % (len(keep) - 40), file=sys.stderr)


def stale_code(build):
    """C objects main is missing, so the tool can say a full build is due."""
    exe = executable(build)
    if not exe:
        return ["main itself"]
    proc = subprocess.run(["ninja", "-C", build, "-n", os.path.basename(exe)],
                          capture_output=True, text=True, env=ninja_env())
    objects = []
    for line in proc.stdout.splitlines():
        match = re.search(r"Compiling (?:C|C\+\+) object (\S+)", line)
        if not match:
            continue
        name = match.group(1)
        if any(word in name for word in ALWAYS_STALE):
            continue
        if "field_camera_zones" in name:
            continue  # the camera table travels as data
        objects.append(name)
    return objects


def atomic_copy(source, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = "%s.live-tmp%d" % (dest, os.getpid())
    shutil.copy2(source, tmp)
    os.replace(tmp, dest)


def build_data(build, jobs=None, quiet=True):
    """Build and lay out the generation. Returns (changed, seconds, token)."""
    if not shutil.which("ninja"):
        raise RuntimeError("ninja isn't on PATH; use the shell you build the game in")
    rows = data_targets()
    started = time.time()
    command = ["ninja", "-C", build] + (["-j%d" % jobs] if jobs else []) \
        + [target for target, _ in rows]
    proc = subprocess.run(command, capture_output=True, text=True, env=ninja_env())
    if proc.returncode != 0:
        explain_failure(proc.stdout + proc.stderr, "the map data")
        return None, time.time() - started, None
    if not quiet and proc.stdout.strip():
        print(proc.stdout.strip())

    changed = []
    for target, runtime in rows:
        source = os.path.join(build, target)
        dest = os.path.join(build, runtime)
        if not os.path.isfile(source):
            raise RuntimeError("ninja said yes but %s isn't there" % source)
        if os.path.abspath(source) == os.path.abspath(dest):
            continue
        if not os.path.isfile(dest) or not filecmp.cmp(source, dest, shallow=False):
            atomic_copy(source, dest)
            changed.append(runtime)
    # The token tells a running game to look now and to trust the bytes
    # rather than timestamps, which matters where stat has a second of
    # resolution. It goes in by rename too.
    token = "%d-%d" % (int(time.time() * 1000), os.getpid())
    request = os.path.join(build, ".live_reload_request")
    tmp = "%s.tmp%d" % (request, os.getpid())
    with open(tmp, "w") as stream:
        stream.write(token + "\n")
    os.replace(tmp, request)
    return changed, time.time() - started, token


def short_names(paths):
    return ", ".join(os.path.basename(p) for p in paths) if paths else "nothing"


def code_note(build):
    stale = stale_code(build)
    if stale:
        shown = ", ".join(stale[:4]) + (" and %d more" % (len(stale) - 4) if len(stale) > 4 else "")
        return ("C code changed too (%s), and data can't carry that: "
                "rebuild the game with ninja -C %s when you're ready"
                % (shown, os.path.basename(build)))
    return None


def cmd_build(args):
    build, problem = find_build(args.build)
    if problem:
        return fail(problem)
    changed, seconds, _ = build_data(build, args.jobs, quiet=False)
    if changed is None:
        return 1
    print("built the map data in %.1fs: %s changed. A running game with live reload "
          "on picks it up within a second." % (seconds, short_names(changed)))
    note = code_note(build)
    if note:
        print(note + ".")
    return 0


def owners_save(build):
    candidates = []
    if platform.system() == "Darwin":
        candidates.append(os.path.expanduser(
            "~/Library/Application Support/Dazzling Platinum/save.bin"))
    candidates.append(os.path.join(build, "save.bin"))
    for path in candidates:
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
    return None


def map_tile(map_name, root=ROOT):
    """A tile this map really has, for --map without --at.

    Outdoor maps live at coordinates like 111,868, so 0,0 is black space
    the player can walk out of. The map's own events know better: stand
    just south of its first warp (doors open that way), or beside its
    first person or sign. Returns (x, z, why), or None when the map has
    no events to go by.
    """
    directory = map_name[len("MAP_HEADER_"):].lower() \
        if map_name.startswith("MAP_HEADER_") else map_name.lower()
    path = os.path.join(root, "res/field/maps", directory, "events.json")
    try:
        with open(path, encoding="utf-8") as stream:
            events = json.load(stream)
    except (OSError, ValueError):
        return None
    for key, dx, dz, why in (("warp_events", 0, 1, "just south of its first warp"),
                             ("object_events", 1, 0, "beside its first object event"),
                             ("bg_events", 0, 1, "just south of its first background event"),
                             ("coord_events", 1, 0, "beside its first coord event")):
        for event in events.get(key) or []:
            if isinstance(event.get("x"), int) and isinstance(event.get("z"), int):
                return event["x"] + dx, event["z"] + dz, why
    return None


def cmd_run(args):
    build, problem = find_build(args.build)
    if problem:
        return fail(problem)
    exe = executable(build)
    if not exe:
        return fail("%s has no main yet. Build the game once with ninja -C %s, "
                    "then this tool takes over" % (build, os.path.basename(build)))
    if args.map:
        names = [l.strip() for l in open(os.path.join(ROOT, "generated/map_headers.txt"),
                                         encoding="utf-8")
                 if re.fullmatch(r"MAP_HEADER_[A-Z0-9_]+", l.strip())
                 and l.strip() != "MAP_HEADER_COUNT"]
        if args.map not in names:
            close = difflib.get_close_matches(args.map, names, n=3)
            return fail("%s isn't a map%s" % (args.map,
                        "; did you mean %s?" % ", ".join(close) if close else ""))
        if args.at and not re.fullmatch(r"-?\d+,-?\d+", args.at):
            return fail("--at wants x,z in tiles, as in --at 10,12")
        if not args.at:
            tile = map_tile(args.map)
            if tile is None:
                return fail("%s has no warps or events to land beside, and 0,0 "
                            "isn't on most maps. Pass --at x,z with a tile you know"
                            % args.map)
            args.at = "%d,%d" % tile[:2]
            print("no --at, so %s gets %s (%s)" % (args.map, args.at, tile[2]))

    # A copy, refreshed each run. Saving in a live session writes the copy,
    # so a half-finished map can't put the owner's save inside a wall.
    source = os.path.abspath(args.save) if args.save else owners_save(build)
    if args.save and not os.path.isfile(source):
        return fail("%s isn't there" % source)

    changed, seconds, _ = build_data(build, args.jobs)
    if changed is None:
        return 1
    note = code_note(build)
    if note:
        print(note + ". Starting the game you have.")

    copy = os.path.join(build, "live-save.bin")
    if source:
        if os.path.abspath(source) != os.path.abspath(copy):
            atomic_copy(source, copy)
        print("playing on a copy of %s (%s); the original isn't touched"
              % (source, copy))
    else:
        if os.path.exists(copy):
            os.unlink(copy)
        print("no save found, so the game starts fresh on %s" % copy)

    # Keep the player's own settings when the build folder has none yet.
    if platform.system() == "Darwin":
        support = os.path.expanduser("~/Library/Application Support/Dazzling Platinum")
        for name in ("sim_config.ini", "sim_config_prj.ini"):
            if not os.path.exists(os.path.join(build, name)) \
                    and os.path.isfile(os.path.join(support, name)):
                shutil.copy2(os.path.join(support, name), os.path.join(build, name))

    env = ninja_env()
    env["SIM_LIVE_RELOAD"] = "1"
    env["SIM_SAVE_PATH"] = copy
    if args.map:
        env["SIM_LIVE_WARP"] = "%s:%s" % (args.map, args.at or "0,0")
    print("starting %s with live reload on. Edit a map, then run live.py watch "
          "beside it (or press Cmd+R / Ctrl+R after live.py build)."
          % os.path.basename(exe))
    try:
        return subprocess.run([exe], cwd=build, env=env).returncode
    except KeyboardInterrupt:
        return 0


def snapshot():
    state = {}
    paths = [os.path.join(ROOT, p) for p in WATCH_FILES]
    for tree in WATCH_TREES:
        for dirpath, dirs, files in os.walk(os.path.join(ROOT, tree)):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
            paths += [os.path.join(dirpath, f) for f in files]
    for path in paths:
        try:
            info = os.stat(path)
            state[path] = (info.st_mtime_ns, info.st_size)
        except OSError:
            state[path] = None
    return state


def wait_for_answer(build, token, timeout=6.0):
    """What the game wrote about this request, or None if none is running."""
    status = os.path.join(build, ".live_reload_status.json")
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with open(status) as stream:
                answer = json.load(stream)
            if answer.get("request") == token and answer.get("status") in ("done", "refused"):
                return answer
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    return None


def watch_round(build, jobs, edited, last_note=None):
    """One watch round. Returns the C note it last printed.

    A round that can't lay its files out -- on Windows, a game started
    without live reload keeps its archives mapped and the rename fails --
    says what happened and keeps watching, because the next save usually
    fixes it and a traceback helps nobody mid-edit.
    """
    names = ", ".join(sorted(os.path.relpath(p, ROOT) for p in edited)[:4])
    if len(edited) > 4:
        names += " and %d more" % (len(edited) - 4)
    started = time.time()
    try:
        changed, seconds, token = build_data(build, jobs)
    except (OSError, RuntimeError) as error:
        print("[%s] %s: couldn't lay the data out (%s). The game kept its "
              "data, and I'm still watching"
              % (time.strftime("%H:%M:%S"), names, error), flush=True)
        return last_note
    if changed is None:
        print("[%s] %s: build failed after %.1fs (above); the game kept its data"
              % (time.strftime("%H:%M:%S"), names, seconds), flush=True)
    else:
        answer = wait_for_answer(build, token)
        total = time.time() - started
        if answer is None:
            print("[%s] %s -> %s in %.1fs; no game answered, so it'll reload "
                  "when one runs with live reload on"
                  % (time.strftime("%H:%M:%S"), names, short_names(changed), total),
                  flush=True)
        else:
            print("[%s] %s -> %s in %.1fs; game: %s"
                  % (time.strftime("%H:%M:%S"), names, short_names(changed), total,
                     answer.get("message", answer.get("status", "?"))), flush=True)
    # A header.json or C edit builds no data worth having, and saying
    # "nothing changed" about it sends people looking in the wrong place.
    # The same note doesn't repeat every round.
    try:
        note = code_note(build)
    except (OSError, RuntimeError):
        note = None
    if note and note != last_note:
        print("  %s." % note, flush=True)
    return note


def cmd_watch(args):
    build, problem = find_build(args.build)
    if problem:
        return fail(problem)
    print("watching %s and the camera table for %s. Ctrl+C stops."
          % (", ".join(WATCH_TREES), os.path.basename(build)))
    before = snapshot()
    last_note = None
    try:
        while True:
            time.sleep(0.4)
            now = snapshot()
            if now == before:
                continue
            # Editors and asset tools write in bursts. Wait until the tree
            # stands still, so one save doesn't become three builds.
            while True:
                time.sleep(0.4)
                settled = snapshot()
                if settled == now:
                    break
                now = settled
            edited = [p for p in set(now) | set(before) if now.get(p) != before.get(p)]
            before = now
            last_note = watch_round(build, args.jobs, edited, last_note)
            # `before` stays the state that was built, so a source that
            # moved during the build gets its own round on the next poll.
    except KeyboardInterrupt:
        print("\nstopped watching.")
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build", help="build folder (default: the newest for this machine)")
    parser.add_argument("-j", "--jobs", type=int, help="ninja jobs")
    subs = parser.add_subparsers(dest="command", required=True)
    run = subs.add_parser("run", help="start the game with live reload on")
    run.add_argument("--save", help="save to copy (default: your own save)")
    run.add_argument("--map", help="warp here once the field is free, as in MAP_HEADER_TWINLEAF_TOWN")
    run.add_argument("--at", help="tile x,z for --map")
    run.set_defaults(func=cmd_run)
    subs.add_parser("build", help="build only the data and tell the game").set_defaults(func=cmd_build)
    subs.add_parser("watch", help="rebuild the data whenever a source changes").set_defaults(func=cmd_watch)
    args = parser.parse_args()
    try:
        return args.func(args)
    except RuntimeError as error:
        return fail(str(error))


if __name__ == "__main__":
    sys.exit(main())
