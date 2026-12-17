#!/usr/bin/env python3
"""Headless Metal before/after screenshot harness for the HD-2D remaster renderer. Standard library only.

Usage:
  python3 tools/dazzling/remaster/shots.py --game build_macos --out /tmp/claude/shots/<label>
        [--only jubilife_day,canalave_night] [--modes off,on] [-j 2]
        [--scale 6] [--window 1920x1080] [--perf] [--perf-frames 600] [--list]

Every (scene, mode) pair is its own game process (SIM_CONTROL=stdio lockstep, docs/headless_protocol.md) driven
by tools/dazzling/test/run.py's GameClient, so OFF and ON runs get byte-for-byte identical command sequences:
  1. import tools/dazzling/test/fixtures/eterna_forest_grass.sav (Arc 2 save, five Pokemon, Lv ~29), press through
     the title and Continue (as the save_load_* scenarios do), close the Journal, wait until the field is idle;
  2. warp to the scene's map/tile/facing (retrying while a field task is running), settle;
  3. dialogue scenes: `talk` to the NPC and step until the message box is open and the text has printed;
  4. screenshot (the presented frame, read back from the SDL GPU swapchain-sized target) -> BMP -> PNG.
--perf additionally steps --perf-frames frames after the screenshot and reports the uncapped render rate
(wall clock around one `step` command, no per-frame protocol round trips) plus the `perf` telemetry.

Time of day is forced with SIM_FIXED_RTC (libntr sim_headless.cpp; the RTC starts at that instant and advances
1/60 s per rendered frame): day 12:00, twilight 18:00, night 21:00 (src/rtc.c TimeOfDayForHour: 17-19 twilight,
20-23 night). Boot + warp take about 2 minutes of game time, so the hour does not change.

Environment, identical for OFF and ON except SIM_FX_REMASTER:
  SIM_RENDERER=gpu (Metal), ScreenLayout=wide (the app's default 16:9 layout), InternalResolutionScale=--scale,
  WindowWidth/WindowHeight=--window; SIM_HEADLESS_INTERACTIVE_FX=1 so the game-side FX lanes follow the
  sim_config_prj.ini written below (the app defaults: scene lights, rim light, weather FX, particle boost, Gen 5
  field camera, load radius 3) instead of the headless "everything off" rule; SIM_FX_WEATHER=1 (libntr GPU
  weather lane ignores the interactive switch). Off: overworld cinematics (they move the camera on map entry),
  the follower (headless default), water reflections and the texture pack (app defaults off / not vanilla art).
  OFF = SIM_FX_REMASTER=0, ON = SIM_FX_REMASTER=1.

Output (--out): <scene>_<mode>.png (+ .bmp with --keep-bmp), <scene>_compare.png (OFF | ON side by side),
index.html, results.json, logs/<scene>_<mode>.stderr.log. Exit status 1 if any run failed.
"""
import argparse
import concurrent.futures
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
TEST = os.path.join(ROOT, "tools", "dazzling", "test")
sys.path.insert(0, TEST)
sys.path.insert(0, os.path.join(TEST, "gen5"))
import run as R  # noqa: E402  GameClient / run-dir setup
import img as IMG  # noqa: E402  stdlib BMP reader / PNG writer

SAVE = os.path.join(TEST, "fixtures", "eterna_forest_grass.sav")
RTC = {name: f"2026-01-02T{hour}:00" for name, hour in (
    ("dawn", "05:30"), ("day", "12:00"), ("golden", "17:30"), ("twilight", "18:00"), ("night", "21:00"))}

JUBILIFE = "MAP_HEADER_JUBILIFE_CITY"
# name -> scene. x/z are global tile coordinates (res/field/maps/<map>/events.json); the camera follows the player.
SCENES = {
    # Pokemon Center door (180,776) south of the player, Poke Mart door (179,766) north
    "jubilife_day": dict(map=JUBILIFE, x=176, z=771, dir="DIR_SOUTH", time="day",
                         what="Jubilife City, Pokemon Center + Poke Mart"),
    "jubilife_twilight": dict(map=JUBILIFE, x=176, z=771, dir="DIR_SOUTH", time="twilight",
                              what="Jubilife City at twilight"),
    "jubilife_night": dict(map=JUBILIFE, x=176, z=771, dir="DIR_SOUTH", time="night",
                           what="Jubilife City at night (lit windows / PC entrance)"),
    # Route218_OnTransition must use a map-local destination for RollAlphaSlot.
    "route218_day": dict(map="MAP_HEADER_ROUTE_218", x=103, z=752, dir="DIR_WEST", time="day",
                         what="Route 218, sea + Moonbridge"),
    "route218_night": dict(map="MAP_HEADER_ROUTE_218", x=103, z=752, dir="DIR_WEST", time="night",
                           what="Route 218 at night"),
    "eterna_falls_night": dict(map="MAP_HEADER_ETERNA_FOREST", x=40, z=30, dir="DIR_SOUTH", time="night",
                               what="Eterna waterfall: check curtain brightness against the banks"),
    "canalave_golden": dict(map="MAP_HEADER_CANALAVE_CITY", x=46, z=725, dir="DIR_SOUTH", time="golden",
                            what="Canalave: check shadows and lanterns before dusk"),
    # Exercise real map weather, not an override of the final post-processing pass.
    "rain": dict(map="MAP_HEADER_ROUTE_212_SOUTH", x=517, z=847, dir="DIR_SOUTH", time="day",
                 what="Route 212 South: Jan 2 rain outside the house"),
    "fog": dict(map="MAP_HEADER_ROUTE_210_NORTH", x=564, z=517, dir="DIR_SOUTH", time="day",
                what="Route 210 North: fog at Grandma Wilma's house"),
    "snow": dict(map="MAP_HEADER_ROUTE_217", x=318, z=344, dir="DIR_NORTH", time="day",
                 what="Route 217: snow"),
    "distortion": dict(map="MAP_HEADER_DISTORTION_WORLD_1F", x=20, z=20, dir="DIR_SOUTH", time="day",
                       what="Distortion World 1F: remaster bypass control"),
    "canalave_day": dict(map="MAP_HEADER_CANALAVE_CITY", x=46, z=725, dir="DIR_SOUTH", time="day",
                         what="Canalave City, canal + bridge"),
    "canalave_night": dict(map="MAP_HEADER_CANALAVE_CITY", x=46, z=725, dir="DIR_SOUTH", time="night",
                           what="Canalave City at night"),
    "eterna_forest_day": dict(map="MAP_HEADER_ETERNA_FOREST", x=40, z=30, dir="DIR_SOUTH", time="day",
                              what="Eterna Forest: tree canopy, stream, waterfall, cliff"),
    "pokecenter_day": dict(map="MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F", x=8, z=9, dir="DIR_NORTH", time="day",
                           what="Jubilife Pokemon Center 1F (indoor)"),
    # `talk` puts the player on a free tile next to the NPC (north first), facing it, and presses A
    "dialogue_day": dict(map=JUBILIFE, x=172, z=778, dir="DIR_SOUTH", time="day", talk="LOCALID_EXPERT_M_1",
                         what="Dialogue box over the overworld (Jubilife NPC)"),
}
MODES = {"off": "0", "on": "1"}

PRJ = {   # sim_config_prj.ini [General]: the app defaults (SIM_Config_prj_LoadDefaults) made explicit
    "60Fps": "true", "60FpsSpeedFix": "true", "HiResText": "false", "ArenaContext": "true",
    "WeatherLightning": "true", "WeatherFx": "true", "WaterReflections": "false", "SceneLights": "true",
    "SpriteRimLight": "true", "OverworldCinematics": "false", "ParticleBoost": "true", "FieldLoadRadius": "3",
    "Gen5FieldCamera": "true", "FollowerEnabled": "false", "PhenomenaEnabled": "false", "DebugWideCamera": "false",
}
TITLE = [("step", 900)] + [("A", 10), ("step", 290)] * 8 + [("step", 600)]


SETTLE = [180]   # frames after the warp settles, before the shot (--settle)


class RunError(Exception):
    pass


def base_env(mode):
    return {
        "SIM_RENDERER": "gpu",
        "SIM_HEADLESS_INTERACTIVE_FX": "1",
        "SIM_FX_WEATHER": "1",
        "SIM_FX_WATER": "0",  # isolate material water from the old blue mask
        "SIM_FX_REMASTER": MODES[mode],
    }


def field_idle(st):
    return (st.get("app") == "field" and bool(st.get("player")) and st.get("script") is None
            and not st.get("message_waiting"))


def settle(c, budget=1200):
    st = c.state()
    waited = 0
    while waited < budget and not field_idle(st):
        c.cmd({"cmd": "step", "frames": 20})
        waited += 20
        st = c.state()
    return st


def boot(c):
    c.cmd({"cmd": "import_save", "path": SAVE})
    for k, n in TITLE:
        if k == "step":
            c.cmd({"cmd": "step", "frames": n})
        else:
            c.cmd({"cmd": "press", "keys": [k], "frames": n})
    # Continue opens the Journal first: B until the player object exists
    for _ in range(120):
        st = c.state()
        if st.get("app") == "field" and st.get("player"):
            break
        c.cmd({"cmd": "press", "keys": ["B"], "frames": 10})
        c.cmd({"cmd": "step", "frames": 50})
    st = settle(c, 2400)
    if st.get("app") != "field":
        raise RunError(f"boot did not reach the field (app={st.get('app')})")


def warp(c, sc):
    for _ in range(40):
        r = c.cmd({"cmd": "warp", "map": sc["map"], "x": sc["x"], "z": sc["z"], "dir": sc["dir"],
                   "_expect_error": True})
        if r.get("ok"):
            break
        c.cmd({"cmd": "press", "keys": ["B"], "frames": 10})
        c.cmd({"cmd": "step", "frames": 120})
    else:
        raise RunError("warp refused 40 times (a field task kept running)")
    c.cmd({"cmd": "step", "frames": 240})
    st = settle(c, 1800)
    p = st.get("player") or {}
    if st.get("map") != sc["map"]:
        raise RunError(f"warp landed on {st.get('map')} ({p.get('x')},{p.get('z')}), wanted {sc['map']}")
    c.cmd({"cmd": "step", "frames": SETTLE[0]})   # fade-in, map popup, camera settle
    return st


def talk(c, localid):
    c.cmd({"cmd": "talk", "localid": localid})
    for _ in range(60):
        c.cmd({"cmd": "step", "frames": 10})
        st = c.state()
        if st.get("message_waiting") or st.get("signpost_active"):
            break
    else:
        raise RunError(f"talking to {localid} opened no message box")
    c.cmd({"cmd": "step", "frames": 150})   # let the first page print completely


def to_png(bmp, png):
    if shutil.which("sips"):
        r = subprocess.run(["sips", "-s", "format", "png", bmp, "--out", png], capture_output=True)
        if r.returncode == 0 and os.path.exists(png):
            return
    IMG.save_png(png, IMG.load_bmp(bmp))


def run_one(game, out, work, name, mode, args):
    sc = SCENES[name]
    tag = f"{name}_{mode}"
    res = {"scene": name, "mode": mode, "ok": False, "time": sc["time"], "rtc": RTC[sc["time"]]}
    env = base_env(mode)
    env["SIM_FIXED_RTC"] = RTC[sc["time"]]
    ww, wh = args.window.split("x")
    config = {"Renderer": "gpu", "ScreenLayout": "wide", "InternalResolutionScale": str(args.scale),
              "Upscale2DFilter": "Nearest", "WindowWidth": ww, "WindowHeight": wh}
    t0 = time.monotonic()
    c = None
    try:
        c = R.GameClient(game, work, tag, env_extra=env, config_extra=config, prj_extra=PRJ)
        boot(c)
        st = warp(c, sc)
        if sc.get("talk"):
            talk(c, sc["talk"])
            st = c.state()
        p = st.get("player") or {}
        res.update(map=st.get("map"), x=p.get("x"), z=p.get("z"), frame=st.get("frame"))
        bmp = os.path.join(out, tag + ".bmp")
        c.cmd({"cmd": "screenshot", "path": bmp})
        png = os.path.join(out, tag + ".png")
        to_png(bmp, png)
        w, h, _ = IMG.load_bmp(bmp)
        res.update(png=os.path.basename(png), width=w, height=h)
        if not args.keep_bmp:
            os.unlink(bmp)
        try:
            perf = c.cmd({"cmd": "perf"}).get("perf") or {}
            res["internal_scale"] = perf.get("internal_scale")
            res["renderer"] = perf.get("renderer")
            res["wide"] = perf.get("wide")
        except R.GameError:
            pass
        if args.perf:
            c.cmd({"cmd": "perf", "reset": True})
            t = time.monotonic()
            c.cmd({"cmd": "step", "frames": args.perf_frames})
            dt = time.monotonic() - t
            perf = c.cmd({"cmd": "perf"}).get("perf") or {}
            res["perf"] = {"frames": args.perf_frames, "seconds": round(dt, 3),
                           "fps_uncapped": round(args.perf_frames / dt, 1) if dt > 0 else None,
                           "last_cpu_frame_us": perf.get("cpu_frame_us"),
                           "last_render_frame_us": perf.get("render_frame_us"),
                           "gpu_render_passes_per_frame": round(
                               ((perf.get("gpu") or {}).get("total") or {}).get("render_passes", 0)
                               / args.perf_frames, 1)}
        res["ok"] = True
    except (R.GameError, RunError, OSError, ValueError) as e:
        res["error"] = str(e)
        if c is not None:
            res["stderr_tail"] = c.stderr_tail(15)
            try:
                bmp = os.path.join(out, tag + "_FAILED.bmp")
                c.cmd({"cmd": "screenshot", "path": bmp}, timeout=20)
                to_png(bmp, os.path.join(out, tag + "_FAILED.png"))
                os.unlink(bmp)
            except Exception:
                pass
    finally:
        if c is not None:
            try:
                c.close()
            except Exception:
                pass
            try:
                os.makedirs(os.path.join(out, "logs"), exist_ok=True)
                shutil.copy(c.stderr_path, os.path.join(out, "logs", tag + ".stderr.log"))
            except OSError:
                pass
    res["wall_s"] = round(time.monotonic() - t0, 1)
    status = "ok  " if res["ok"] else "FAIL"
    extra = f" {res['perf']['fps_uncapped']} fps" if res.get("perf") else ""
    print(f"{status} {tag:28s} {res.get('map', '')} ({res.get('x')},{res.get('z')}) "
          f"{res.get('width')}x{res.get('height')} {res['wall_s']}s{extra} {res.get('error', '')}", flush=True)
    return res


def stitch(out, name, modes, gap=16):
    imgs = []
    for m in modes:
        bmp_png = os.path.join(out, f"{name}_{m}.png")
        if not os.path.exists(bmp_png):
            return None
        imgs.append(load_png_any(bmp_png))
    if len(imgs) < 2:
        return None
    h = max(i[1] for i in imgs)
    w = sum(i[0] for i in imgs) + gap * (len(imgs) - 1)
    canvas = IMG.blank(w, h, (16, 16, 20))
    x = 0
    for i in imgs:
        IMG.paste(canvas, i, x, 0)
        x += i[0] + gap
    path = os.path.join(out, f"{name}_compare.png")
    IMG.save_png(path, canvas)
    a, b = imgs[0], imgs[1]
    diff = None
    if a[0] == b[0] and a[1] == b[1]:
        if a[2] == b[2]:
            diff = 0.0
        else:   # fraction of differing pixels (row-wise early-out keeps it cheap for identical rows)
            n = 0
            stride = a[0] * 3
            for y in range(a[1]):
                ra, rb = a[2][y * stride:(y + 1) * stride], b[2][y * stride:(y + 1) * stride]
                if ra != rb:
                    n += sum(1 for k in range(0, stride, 3) if ra[k:k + 3] != rb[k:k + 3])
            diff = n / float(a[0] * a[1])
    return os.path.basename(path), diff


def load_png_any(path):
    """PNG -> (w, h, rgb) via sips -> BMP (no PIL here); keeps the stitcher stdlib-only."""
    try:
        from PIL import Image  # optional
        im = Image.open(path).convert("RGB")
        return im.width, im.height, bytearray(im.tobytes())
    except ImportError:
        pass
    tmp = tempfile.mkdtemp(prefix="dz-remaster-png-")
    try:
        bmp = os.path.join(tmp, "x.bmp")
        r = subprocess.run(["sips", "-s", "format", "bmp", path, "--out", bmp], capture_output=True)
        if r.returncode != 0:
            raise RunError(f"sips could not convert {path}: {r.stderr.decode(errors='replace')}")
        return IMG.load_bmp(bmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def write_index(out, results, compares, modes):
    by = {(r["scene"], r["mode"]): r for r in results}
    rows = []
    for name, sc in SCENES.items():
        if not any((name, m) in by for m in modes):
            continue
        cells = []
        for m in modes:
            r = by.get((name, m))
            if r and r.get("png"):
                cells.append(f'<td><a href="{r["png"]}"><img src="{r["png"]}"></a><br>{m.upper()}'
                             + (f' &middot; {r["perf"]["fps_uncapped"]} fps' if r.get("perf") else "") + "</td>")
            else:
                err = html.escape((r or {}).get("error", "not run"))
                cells.append(f"<td class=fail>{m.upper()} FAILED: {err}</td>")
        cmp_name, diff = compares.get(name, (None, None))
        dtxt = "" if diff is None else f" &middot; {diff * 100:.2f}% pixels differ"
        link = f' &middot; <a href="{cmp_name}">side by side</a>' if cmp_name else ""
        rows.append(f"<h2>{html.escape(name)}</h2><p>{html.escape(sc['what'])} &middot; "
                    f"{html.escape(sc['map'])} ({sc['x']},{sc['z']}) {sc['dir']} &middot; {sc['time']} "
                    f"({RTC[sc['time']][11:16]}){dtxt}{link}</p><table><tr>{''.join(cells)}</tr></table>")
    page = ("<!doctype html><meta charset=utf-8><title>Remaster before/after</title><style>"
            "body{background:#111;color:#ddd;font:14px -apple-system,sans-serif;margin:20px}"
            "img{width:100%;image-rendering:auto}td{width:50%;vertical-align:top;text-align:center}"
            "table{width:100%}.fail{color:#f66}a{color:#8cf}</style>"
            "<h1>HD-2D remaster: OFF vs ON</h1>" + "".join(rows))
    with open(os.path.join(out, "index.html"), "w") as f:
        f.write(page)


def resolve_game(path):
    p = os.path.abspath(path)
    if os.path.isdir(p):
        p = os.path.join(p, "main")
    if not os.path.exists(p):
        raise SystemExit(f"{p} not found: build first (tools/macos/build.sh dev)")
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default=os.path.join(ROOT, "build_macos"), help="build dir (with main) or binary")
    ap.add_argument("--out", required=False, help="output dir")
    ap.add_argument("--only", default="", help="comma-separated scene names (default all)")
    ap.add_argument("--modes", default="off,on")
    ap.add_argument("-j", "--jobs", type=int, default=None, help="parallel games (default 2; 1 with --perf)")
    ap.add_argument("--scale", type=int, default=6, help="InternalResolutionScale (default 6)")
    ap.add_argument("--window", default="1920x1080", help="window size in points (default 1920x1080)")
    ap.add_argument("--perf", action="store_true", help="also time --perf-frames uncapped frames per run")
    ap.add_argument("--perf-frames", type=int, default=600)
    ap.add_argument("--keep-bmp", action="store_true")
    ap.add_argument("--settle", type=int, default=180, help="frames to wait after the warp before the shot")
    ap.add_argument("--list", action="store_true", help="list scenes and exit")
    ap.add_argument("--scene", action="append", default=[], metavar="NAME=MAP,X,Z,DIR,TIME[,TALK_LOCALID]",
                    help="add/override a scene (exploration), e.g. "
                         "forest2=MAP_HEADER_ETERNA_FOREST,20,60,DIR_SOUTH,day; implies --only of the given names "
                         "unless --only is set")
    args = ap.parse_args()
    for spec in args.scene:
        name, _, rest = spec.partition("=")
        f = rest.split(",")
        if not name or not all(c.isascii() and (c.isalnum() or c in '_-') for c in name) or len(f) < 5 or f[4] not in RTC:
            ap.error(f"bad --scene {spec!r}")
        mp = f[0] if f[0].startswith("MAP_HEADER_") else "MAP_HEADER_" + f[0].upper()
        SCENES[name] = dict(map=mp, x=int(f[1]), z=int(f[2]), dir=f[3] if f[3].startswith("DIR_") else "DIR_" + f[3].upper(),
                            time=f[4], what=f"ad-hoc {spec}")
        if len(f) > 5 and f[5]:
            SCENES[name]["talk"] = f[5]
    if args.scene and not args.only:
        args.only = ",".join(s.partition("=")[0] for s in args.scene)
    if args.list:
        for n, sc in SCENES.items():
            print(f"{n:20s} {sc['map']} ({sc['x']},{sc['z']}) {sc['dir']} {sc['time']}  {sc['what']}")
        return 0
    if not args.out:
        ap.error("--out is required")
    names = [n for n in args.only.split(",") if n] or list(SCENES)
    bad = [n for n in names if n not in SCENES]
    modes = [m for m in args.modes.split(",") if m]
    if not modes or len(set(modes)) != len(modes) or len(set(names)) != len(names):
        ap.error("specify at least one mode, without duplicate scenes or modes")
    if args.perf and args.perf_frames <= 0:
        ap.error("--perf-frames must be positive")
    if bad or any(m not in MODES for m in modes):
        ap.error(f"unknown scene/mode: {bad or modes} (scenes: {', '.join(SCENES)})")
    SETTLE[0] = args.settle
    if args.jobs is None:
        args.jobs = 1 if args.perf else 2
    game = resolve_game(args.game)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="dz-remaster-shots-")
    jobs = [(n, m) for n in names for m in modes]
    print(f"{len(jobs)} runs, -j {args.jobs}, scale {args.scale}, window {args.window}, game {game}", flush=True)
    results = []
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
            futs = [ex.submit(run_one, game, out, work, n, m, args) for n, m in jobs]
            for f in futs:
                results.append(f.result())
    finally:
        shutil.rmtree(work, ignore_errors=True)
    compares = {}
    if len(modes) >= 2:
        passed = {(r['scene'], r['mode']) for r in results if r['ok']}
        for n in names:
            if not all((n, m) in passed for m in modes):
                continue  # Never compare stale screenshots from a previous run.
            r = stitch(out, n, modes)
            if r:
                compares[n] = r
                # A stock binary that ignores SIM_FX_REMASTER must not pass as a successful A/B.
                if n == 'jubilife_day' and r[1] == 0 and 1 <= args.scale <= 6:
                    print('FAIL: Jubilife unchanged; check the renderer, scale and remaster switch.')
                    for result in results:
                        if result['scene'] == n and result['mode'] == 'on':
                            result.update(ok=False, error='No remaster effect in Jubilife')
    write_index(out, results, compares, modes)
    summary = {"args": vars(args), "results": results,
               "compares": {k: {"png": v[0], "diff_fraction": v[1]} for k, v in compares.items()}}
    if args.perf:
        fps = {}
        for m in modes:
            vals = [r["perf"]["fps_uncapped"] for r in results if r["mode"] == m and r.get("perf")]
            if vals:
                fps[m] = {"min": min(vals), "mean": round(sum(vals) / len(vals), 1)}
        summary["perf_summary"] = fps
        for m, v in fps.items():
            print(f"perf {m}: uncapped fps min {v['min']} mean {v['mean']} (60 fps budget = 16.7 ms)")
    with open(os.path.join(out, "results.json"), "w") as f:
        json.dump(summary, f, indent=1)
    print(f"index: {os.path.join(out, 'index.html')}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
