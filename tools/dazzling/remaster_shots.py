#!/usr/bin/env python3
"""Deterministic before/after screenshots for the HD-2D remaster work.

One headless process per time of day (the RTC is fixed at process start via
SIM_FIXED_RTC, so times cannot share a process), driven through the lockstep
protocol in tools/dazzling/repro_lib.py (see docs/headless_protocol.md).
Scenes run in the pinned order below with fixed step counts, so a full
``--remaster 0`` run and a full ``--remaster 1`` run land on identical
frames: same NPC wander phase, same water/weather animation phase, same
simulated clock at every shot. That guarantee only holds for runs with the
same --times/--scenes selection, because a filtered run reaches a scene at
an earlier absolute frame; the manifest records the frame of every shot so
mismatched comparisons are obvious.

The golden, puddle, cave, menu and battle additions keep the original
day/twilight/night shots on their original frames. Golden (17:30) is a new
process, so adding it to existing scenes cannot move their other times.
Scenes added to existing times are appended after the original fifteen,
never inserted among them, and the manifest's ``scene_order`` note records
that boundary. The dialogue cleanup this requires runs after the dialogue
screenshot, so it is not part of that shot's frame either.

Usage:
    python3 tools/dazzling/remaster_shots.py --out /tmp/dp-shots/before --remaster 0
    python3 tools/dazzling/remaster_shots.py --out /tmp/dp-shots/after  --remaster 1
    python3 tools/dazzling/remaster_shots.py --out /tmp/x --times night --scenes jubilife
    python3 tools/dazzling/remaster_shots.py --list-scenes

Filenames (NN_<time>_<scene>.png) deliberately exclude --label, so the
before and after directories diff and pair up name for name. The label lives
in manifest.json alongside the map, tile, facing, RTC, seed, effective env,
frame, render-stage flags (which FX passes actually ran), perf telemetry and
basic image stats for every shot.

Known cosmetics: headless mode forces uncapped fast-forward, so the renderer
draws a ">> MAX" badge top-right, and wide layout draws its panel tab at the
right edge. Both are in the present stage, which is also where post-FX lands,
so they cannot be captured around; they are pixel-identical before and after.
"""

import argparse
import hashlib
import json
import os
import statistics
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import repro_lib
from repro_lib import ReproSession

TIMES = {
    "day": "2026-01-02T12:00:00",
    # 18:00 is already deep dusk in the stock lighting, so it cannot show a
    # low warm sun or water glints. 17:30 can, while still sitting close to
    # the remaster's 17:45 twilight anchor.
    "golden": "2026-01-02T17:30:00",
    "twilight": "2026-01-02T18:00:00",
    "night": "2026-01-02T22:00:00",
}

# Fixed frame budget per scene. 240 matches verify_route218.py's post-warp
# step; the extra 120 clears the map banner and fade with margin on every
# map tried, cities included. Dialogue adds a fixed 600 after the message
# starts waiting, so the text is fully typed and the box is at rest. The
# menu gets the 10-frame key press and 120-frame settle the visual suite
# uses for the X menu. Battle polls for the command menu in 10-frame steps,
# like dialogue polls for its box, then adds a fixed 90 so the intro is at
# rest; the manifest records both poll counts.
WARP_STEP_FRAMES = 240
EXTRA_STEP_FRAMES = 120
DIALOGUE_STEP_FRAMES = 600
DIALOGUE_POLL_FRAMES = 10
DIALOGUE_POLL_TRIES = 60
KEY_PRESS_FRAMES = 10
MENU_STEP_FRAMES = 120
BATTLE_POLL_FRAMES = 10
BATTLE_POLL_TRIES = 720
BATTLE_STEP_FRAMES = 90

# Dismissing the dialogue after its screenshot, so appended scenes can run
# in the same process. B takes the NO branch; three spaced A presses page
# through the reply and close the box. The sequence is fixed rather than
# polled, so the appended scenes start at the same frame in every run with
# the same selection. The menu teardown (B, then 120) is fixed for the same
# reason.
DIALOGUE_TEARDOWN = (("B", 120), ("A", 120), ("A", 120), ("A", 120))
MENU_TEARDOWN = (("B", MENU_STEP_FRAMES),)

# Inline start_battle spec (docs/battle_engine.md), borrowing the visual
# suite's Charmander/Budew pairing. The spec seed makes the parties and the
# battle RNG independent of how many field frames preceded the battle.
BATTLE_SPEC = {
    "cmd": "start_battle",
    "battle_type": "wild",
    "seed": 7,
    "player": [{
        "species": "SPECIES_CHARMANDER",
        "level": 50,
        "moves": ["MOVE_FLAMETHROWER", "MOVE_SCRATCH", "MOVE_EMBER", "MOVE_SLASH"],
    }],
    "opponent": [{
        "species": "SPECIES_BUDEW",
        "level": 30,
        "moves": ["MOVE_ABSORB", "MOVE_GROWTH"],
    }],
}

# The first fifteen scenes are the original set. Their order and frame
# budgets in day/twilight/night do not change; new scenes append after them.
ORIGINAL_SCENE_COUNT = 15

# Scene order is part of the determinism contract: appending is safe,
# reordering shifts the frame (and FX phase) of everything after it.
# Dialogue ended the original list so an open message box could never strand
# a later scene; the appended scenes therefore need its fixed teardown, and
# battle goes last among them because nothing returns from it to the field.
# Coordinates come from res/field/maps/*/events.json warp/object entries and
# tools/everspring/verify_route218.py, then were confirmed by eye.
SCENES = [
    {
        "id": "jubilife_pokecenter",
        "map": "MAP_HEADER_JUBILIFE_CITY",
        "x": 180, "z": 779, "dir": "DIR_NORTH",
        "times": ("day", "golden", "night"),
        "note": "Pokemon Center exterior, 3 tiles south of the door warp (180,776)",
    },
    {
        "id": "jubilife_mart",
        "map": "MAP_HEADER_JUBILIFE_CITY",
        "x": 177, "z": 771, "dir": "DIR_NORTH",
        "times": ("day", "night"),
        "note": "Poke Mart exterior; offset west of the door (179,766) because the school kid who wanders (179,770) stands on the player at the centred tile, and the offset also gets the city fountain and lamps in frame",
    },
    {
        "id": "route218_fountain",
        "map": "MAP_HEADER_ROUTE_218",
        "x": 94, "z": 757, "dir": "DIR_NORTH",
        "times": ("day", "twilight", "night"),
        "note": "Gardevoir Fountain plaza wide (verify_route218 05)",
    },
    {
        "id": "route218_east_bridge",
        "map": "MAP_HEADER_ROUTE_218",
        "x": 104, "z": 752, "dir": "DIR_WEST",
        "times": ("day", "golden", "twilight"),
        "note": "East Moonbridge over open water (verify_route218 03)",
    },
    {
        "id": "route218_west_bridge",
        "map": "MAP_HEADER_ROUTE_218",
        "x": 84, "z": 752, "dir": "DIR_EAST",
        "times": ("day", "twilight"),
        "note": "West Moonbridge over open water (verify_route218 07)",
    },
    {
        "id": "canalave_skybridge",
        "map": "MAP_HEADER_CANALAVE_CITY",
        "x": 44, "z": 692, "dir": "DIR_EAST",
        "times": ("day", "golden", "twilight", "night"),
        "note": "Elevated skybridge; clear of the rival coord event at (48,691)",
    },
    {
        "id": "canalave_overlook",
        "map": "MAP_HEADER_CANALAVE_CITY",
        "x": 55, "z": 705, "dir": "DIR_NORTH",
        "times": ("day",),
        "note": "Harbor overlook; (55,707) cropped the yacht and gave a third of the frame to a foreground roof",
    },
    {
        "id": "canalave_drawbridge",
        "map": "MAP_HEADER_CANALAVE_CITY",
        "x": 46, "z": 724, "dir": "DIR_EAST",
        "times": ("day",),
        "note": "Drawbridge; one tile west of the rival coord event at (47,723), which a warp does not trigger",
    },
    {
        "id": "eterna_falls",
        "map": "MAP_HEADER_ETERNA_FOREST",
        "x": 50, "z": 52, "dir": "DIR_NORTH",
        "times": ("day",),
        "note": "Waterfalls, near framing",
    },
    {
        "id": "eterna_falls_wide",
        "map": "MAP_HEADER_ETERNA_FOREST",
        "x": 50, "z": 60, "dir": "DIR_NORTH",
        "times": ("day", "night"),
        "note": "Waterfalls, wide framing; doubles as the night forest shot",
    },
    {
        "id": "eterna_bridge",
        "map": "MAP_HEADER_ETERNA_FOREST",
        "x": 46, "z": 81, "dir": "DIR_NORTH",
        "times": ("day",),
        "note": "Forest bridge near the south entrance",
    },
    {
        "id": "route202_open",
        "map": "MAP_HEADER_ROUTE_202",
        "x": 174, "z": 807, "dir": "DIR_NORTH",
        "times": ("day", "golden"),
        "note": "Open route for cloud shadows, north of the brook: blossom and sun trees on both sides, tall-grass fields, pilgrim road, footbridge and lanterns below. Trainers are in frame but a warp does not trigger sight",
    },
    {
        "id": "indoor_pokecenter",
        "map": "MAP_HEADER_JUBILIFE_CITY_POKECENTER_1F",
        "x": 8, "z": 7, "dir": "DIR_NORTH",
        "times": ("day",),
        "note": "Jubilife Center 1F; (8,10) pushed the room into the top two thirds, this tile frames the whole room",
    },
    {
        "id": "indoor_mart",
        "map": "MAP_HEADER_JUBILIFE_CITY_MART",
        "x": 5, "z": 6, "dir": "DIR_NORTH",
        "times": ("day",),
        "note": "Jubilife Mart; (4,8) left the room in the top two thirds, this tile frames it whole",
    },
    {
        "id": "jubilife_dialogue",
        "map": "MAP_HEADER_JUBILIFE_CITY",
        "x": 172, "z": 782, "dir": "DIR_NORTH",
        "times": ("day", "night"),
        "talk": "LOCALID_EXPERT_M_1",
        "note": "NPC dialogue with a YES/NO choice box, Trainers School and Center behind. The first pick, LOCALID_ACE_TRAINER_F at (145,761), put both characters behind a foreground roof with only their heads showing. talk() repositions the player adjacent to the NPC, so the captured tile differs from the warp tile",
    },
    # Appended after the original fifteen. Adding any of these earlier in
    # the list would shift the frame of every original day/night shot after
    # it, so their place here is part of the contract too.
    {
        "id": "route212_puddles",
        "map": "MAP_HEADER_ROUTE_212_SOUTH",
        "x": 485, "z": 848, "dir": "DIR_NORTH",
        "times": ("day",),
        "note": "Real puddle textures (puddle/puddle_b/puddlep in map_texture_set_012, shared with Pastoria) with the player standing in the centre puddle, so the stock reflection is in frame too, and the lake at the left puts puddle and open water in one shot. The map's yearly weather is rain on 2026-01-02, which is the point for rain rings but suppresses sun glint; there are no lamps near, so no night shot",
    },
    {
        "id": "pastoria_puddles",
        "map": "MAP_HEADER_PASTORIA_CITY",
        "x": 591, "z": 850, "dir": "DIR_NORTH",
        "times": ("day", "golden"),
        "note": "The clear-sky companion to route212_puddles, using the same map_texture_set_012 puddles in southwest Pastoria. Rain makes Route 212 a poor place to judge puddle glint, so this shot carries the sunny and golden-hour version; (587,851) and (590,852) put the player behind the tree line, and (591,851) dithered the player through it, and there are no lamps near these puddles",
    },
    {
        "id": "victory_road_cave_water",
        "map": "MAP_HEADER_VICTORY_ROAD_B1F",
        "x": 27, "z": 35, "dir": "DIR_NORTH",
        "times": ("day",),
        "note": "Cave preset with water: Victory Road B1F pools (dun_sea) from the south shore, clear weather and no trainer in sight range. Mt. Coronet B1F has the water but its fog whites the frame out, and Coronet 1F south is lava with Cyrus standing in it. Day only, because the cave preset does not take the time of day",
    },
    {
        "id": "jubilife_menu",
        "map": "MAP_HEADER_JUBILIFE_CITY",
        "x": 180, "z": 779, "dir": "DIR_NORTH",
        "times": ("day", "night"),
        "menu": True,
        "note": "Field X menu over the jubilife_pokecenter framing, to show UI is neither graded nor blurred by the overworld pass. Night is the stronger shot, since the lamps and grade are active behind the menu; the menu covers the right third and leaves the Center, lamps and player visible",
    },
    {
        "id": "battle_wild_route202",
        "map": "MAP_HEADER_ROUTE_202",
        "x": 174, "z": 807, "dir": "DIR_NORTH",
        "times": ("day", "night"),
        "battle": True,
        "note": "Seeded wild start_battle from the route202_open tile, captured at the command menu. The field remaster has just been armed on this map for the warp settle, so the shot shows whether battle stays disarmed and whether anything stale survives the transition; state reports no map or player in battle, so the manifest keeps the pre-battle field state in detail",
    },
]

# The save has not seen Everspring yet (VAR_EVERSPRING_RIVAL_SCENE_STATE=0).
# verify_route218.py keeps Barry visible at his plaza spot while stopping the
# coord event from hijacking viewpoints; the same neutralization applies.
NEUTRALIZE_FLAGS = {"FLAG_HIDE_EVERSPRING_RIVAL": False}
NEUTRALIZE_VARS = {"VAR_EVERSPRING_RIVAL_SCENE_STATE": 1}
STATE_VARS_OF_INTEREST = [
    "VAR_EVERSPRING_RIVAL_SCENE_STATE",
    "VAR_JUBILIFE_CITY_STATE",
    "VAR_CANALAVE_CITY_STATE",
    "VAR_ROUTE_202_STATE",
    "VAR_ETERNA_FOREST_FOLLOWER_CHERYL_STATE",
]

FX_ENV = {
    # Interactive FX is what makes headless look like the real game: Gen 5
    # field camera, load radius 5, scene lights (src/port/sim_config_prj.c).
    # Without it the baseline would use the stock DS camera.
    "SIM_HEADLESS_INTERACTIVE_FX": "1",
    "SIM_FX_WEATHER": "1",
    # The battle HUD is on in the app but off headless unless asked for, and
    # without it the wide layout covers the arena with the bottom touch
    # panel. It only gates battle UI; a field shot with and without it is
    # byte-identical, so setting it for every process does not move the
    # original field baseline.
    "SIM_FX_BATTLEHUD": "1",
    # Screen-space blue-hue water mask, off by default in the game because it
    # false-positives (see sim_config_prj.c). It is on here because the
    # remaster comparison was asked for with it, but know what it does to the
    # baseline: Jubilife pavement, the Route 202 road and indoor floors
    # ripple like water, and night Jubilife melts outright. Route 218 and
    # Canalave are exempted in fx_weather.c and stay clean. For a baseline
    # that looks like the shipped game, add --env SIM_FX_WATER=0.
    "SIM_FX_WATER": "1",
    "SIM_FX_CINE": "0",
}


class WindowSession(ReproSession):
    """ReproSession plus WindowWidth/WindowHeight in its sim_config.ini.

    ReproSession has no config hook and writes the ini inside start(), just
    before spawning the game, so the one interposition point is the spawn
    itself. The patch is scoped to this start() call and restored after it.
    window=None keeps the engine default (1024x576 for wide layout).
    """

    def __init__(self, *args, window=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.window = window

    def start(self):
        if not self.window:
            return super().start()
        real_popen = repro_lib.subprocess.Popen
        width, height = self.window

        def popen_with_window(argv, cwd=None, **kwargs):
            with open(os.path.join(cwd, "sim_config.ini"), "a", encoding="utf-8") as f:
                f.write(f"WindowWidth={width}\nWindowHeight={height}\n")
            return real_popen(argv, cwd=cwd, **kwargs)

        repro_lib.subprocess.Popen = popen_with_window
        try:
            return super().start()
        finally:
            repro_lib.subprocess.Popen = real_popen


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def png_size(path):
    with open(path, "rb") as f:
        header = f.read(24)
    if header[:8] != b"\x89PNG\r\n\x1a\n":
        return None, None
    return struct.unpack(">II", header[16:24])


def bmp_stats(path):
    """Sampled mean/stdev of a BMP's pixels, enough to catch a black frame."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"BM" or len(data) < 54:
        return {}
    offset = struct.unpack_from("<I", data, 10)[0]
    pixels = data[offset:]
    sample = pixels[::997]  # prime stride, so channels and rows both rotate
    if not sample:
        return {}
    return {
        "sample_mean": round(statistics.fmean(sample), 2),
        "sample_stdev": round(statistics.pstdev(sample), 2),
    }


def is_field_idle(state):
    # field_ready matters here: an open X menu still reports app=field with
    # no script and no message, and only field_ready=False shows a field
    # task is running.
    return (
        state.get("app") == "field"
        and state.get("field_ready") is True
        and state.get("script") is None
        and not state.get("message_waiting")
    )


def recover(sess):
    """Try to get back to an idle field after a scene misbehaves.

    Returns True when the session is usable again. A battle or a dead process
    is not recoverable by button presses; the caller restarts the process.
    """
    try:
        for _ in range(20):
            state = sess.state()
            if is_field_idle(state):
                return True
            if state.get("app") != "field":
                return False
            # B first, so a stuck X menu closes instead of A selecting its
            # highlighted entry; A then pages through any dialogue.
            sess.press(["B"], frames=8)
            sess.step(30)
            if is_field_idle(sess.state()):
                return True
            sess.press(["A"], frames=8)
            sess.step(60)
        return is_field_idle(sess.state())
    except Exception:
        return False


def optional(fn):
    try:
        return fn()
    except Exception:
        return None


def slim_state(state):
    return {k: state.get(k) for k in
            ("app", "map", "map_id", "field_ready", "player", "script",
             "message_waiting", "signpost_active", "battle")}


class TimeRun:
    """All scenes for one time of day, normally in a single game process."""

    def __init__(self, args, time_name, scenes, extra_env):
        self.args = args
        self.time_name = time_name
        self.rtc = TIMES[time_name]
        self.scenes = scenes
        self.extra_env = extra_env
        self.sess = None
        self.process = None
        self.processes = []
        self.shots = []
        self.failures = []

    def env(self):
        env = {
            "SIM_CONTROL": "stdio",
            "SIM_HEADLESS": "1",
            "SIM_MAC_BACKGROUND_APP": "1",
            "SDL_MAC_BACKGROUND_APP": "1",
            "SIM_RENDERER": "gpu",
            "SIM_FIXED_RTC": self.rtc,
            "SIM_SEED": str(self.args.seed),
            "SIM_SAVE_PATH": "<run_dir>/save.bin",
        }
        env.update(self.extra_env)
        return env

    def start_process(self):
        attempt = len(self.processes) + 1
        log_dir = os.path.join(self.args.out, "logs", f"{self.time_name}-{attempt}")
        os.makedirs(log_dir, exist_ok=True)
        self.process = {
            "time": self.time_name,
            "rtc": self.rtc,
            "attempt": attempt,
            "scenes": [],
            "stderr_log": os.path.relpath(os.path.join(log_dir, "game.stderr.log"), self.args.out),
        }
        self.processes.append(self.process)
        started = time.time()
        self.process["_started"] = started
        self.sess = WindowSession(
            build_dir=self.args.build_dir,
            save=self.args.save,
            layout="wide",
            renderer="gpu",
            cine=False,
            out_dir=log_dir,
            extra_env=self.extra_env,
            seed=self.args.seed,
            rtc=self.rtc,
            resolution_scale=self.args.scale,
            window=self.args.window,
        ).start()
        boot_state = self.sess.boot_to_field()
        self.process["boot_seconds"] = round(time.time() - started, 2)
        self.process["boot_frame"] = boot_state.get("frame")
        self.process["boot_map"] = boot_state.get("map")
        initial = self.sess.state(vars=STATE_VARS_OF_INTEREST)
        self.process["initial_vars"] = initial.get("vars")
        for name, value in NEUTRALIZE_FLAGS.items():
            self.sess.set_flag(name, value)
        for name, value in NEUTRALIZE_VARS.items():
            self.sess.set_var(name, value)
        # Zero the cumulative perf counters so the end-of-process snapshot
        # covers scene work only, not the title screen.
        optional(lambda: self.sess.cmd({"cmd": "perf", "reset": True}))

    def close_process(self, reason=None):
        if self.sess is None:
            if self.process and "_started" in self.process:
                if reason:
                    self.process["closed_early"] = reason
                self.process["runtime_seconds"] = round(
                    time.time() - self.process.pop("_started"), 2)
            return
        perf = optional(lambda: self.sess.cmd({"cmd": "perf"}))
        if perf:
            self.process["perf_end"] = perf.get("perf")
            self.process["final_frame"] = perf.get("frame")
        samples = [
            s["perf"] for s in self.shots
            if s["time"] == self.time_name and s.get("perf") and s.get("process_attempt") == self.process["attempt"]
        ]
        if samples:
            self.process["perf_median_of_shots"] = {
                key: statistics.median(s[key] for s in samples if key in s)
                for key in ("cpu_frame_us", "render_frame_us")
                if any(key in s for s in samples)
            }
        if reason:
            self.process["closed_early"] = reason
        self.process["runtime_seconds"] = round(time.time() - self.process.pop("_started"), 2)
        self.sess.close()
        self.sess = None

    def capture(self, scene):
        index = SCENES.index(scene) + 1
        name = f"{index:02d}_{self.time_name}_{scene['id']}"
        problems = []
        detail = {}
        frame_before = self.sess.state().get("frame")
        self.sess.warp(scene["map"], scene["x"], scene["z"], scene["dir"],
                       settle_frames=WARP_STEP_FRAMES)
        self.sess.step(EXTRA_STEP_FRAMES)
        # Read-only, so it costs no frames. Weather is the difference
        # between the two puddle scenes and explains the cave and rain
        # presets in the manifest.
        detail["weather"] = optional(lambda: self.sess.inspect("weather").get("data"))

        if scene.get("talk"):
            reply = self.sess.cmd({"cmd": "talk", "localid": scene["talk"]})
            if not reply.get("ok"):
                raise RuntimeError(f"talk {scene['talk']} failed: {reply}")
            detail["talk_reply"] = reply
            waited = 0
            for _ in range(DIALOGUE_POLL_TRIES):
                if self.sess.state().get("message_waiting"):
                    break
                self.sess.step(DIALOGUE_POLL_FRAMES)
                waited += DIALOGUE_POLL_FRAMES
            detail["dialogue_poll_frames"] = waited
            self.sess.step(DIALOGUE_STEP_FRAMES)
        elif scene.get("menu"):
            self.sess.press(["X"], frames=KEY_PRESS_FRAMES)
            self.sess.step(MENU_STEP_FRAMES)
        elif scene.get("battle"):
            # State reports no map or player once the battle starts, so this
            # is the only record of where the battle was started from.
            detail["pre_battle_state"] = slim_state(self.sess.state())
            detail["battle_spec"] = {k: v for k, v in BATTLE_SPEC.items() if k != "cmd"}
            reply = self.sess.cmd(dict(BATTLE_SPEC))
            if not reply.get("ok"):
                raise RuntimeError(f"start_battle failed: {reply}")
            waited = 0
            for _ in range(BATTLE_POLL_TRIES):
                if (self.sess.state().get("battle") or {}).get("waiting"):
                    break
                self.sess.step(BATTLE_POLL_FRAMES)
                waited += BATTLE_POLL_FRAMES
            detail["battle_poll_frames"] = waited
            self.sess.step(BATTLE_STEP_FRAMES)

        state = self.sess.state()
        perf_reply = optional(lambda: self.sess.cmd({"cmd": "perf"})) or {}
        render = optional(lambda: self.sess.inspect("render").get("data"))
        png = self.sess.screenshot(os.path.join(self.args.out, name + ".png"))
        bmp = os.path.splitext(png)[0] + ".bmp"
        # screenshot() falls back to the BMP when sips is missing; only a PNG
        # gets PNG stats, and the BMP is then the deliverable itself.
        image = {"file": os.path.basename(png), "bytes": os.path.getsize(png),
                 "sha256": sha256_of(png)}
        if png.lower().endswith(".png"):
            image["width"], image["height"] = png_size(png)
        if os.path.exists(bmp):
            image.update(bmp_stats(bmp))
            if not self.args.keep_bmp and bmp != png:
                os.remove(bmp)

        player = state.get("player") or {}
        if scene.get("battle"):
            battle = state.get("battle") or {}
            if state.get("app") != "battle":
                problems.append(f"app is {state.get('app')}, wanted battle")
            if not battle.get("waiting"):
                problems.append("battle is not waiting at the command menu")
            species = [b.get("species") for b in battle.get("battlers") or []]
            wanted = [BATTLE_SPEC[side][0]["species"] for side in ("player", "opponent")]
            if species != wanted:
                problems.append(f"battlers are {species}, wanted {wanted}")
            pre = detail.get("pre_battle_state") or {}
            pre_player = pre.get("player") or {}
            if pre.get("map") != scene["map"] or (pre_player.get("x"), pre_player.get("z")) != (scene["x"], scene["z"]):
                problems.append(
                    f"battle started from {pre.get('map')} "
                    f"({pre_player.get('x')},{pre_player.get('z')}), "
                    f"wanted {scene['map']} ({scene['x']},{scene['z']})")
            if pre.get("field_ready") is not True:
                problems.append("field was not ready before start_battle")
        else:
            if state.get("map") != scene["map"]:
                problems.append(f"map is {state.get('map')}, wanted {scene['map']}")
            if state.get("app") != "field":
                problems.append(f"app is {state.get('app')}, wanted field")
            if scene.get("talk"):
                if not state.get("message_waiting"):
                    problems.append("dialogue is not waiting at capture time")
            else:
                if (player.get("x"), player.get("z")) != (scene["x"], scene["z"]):
                    problems.append(
                        f"player at ({player.get('x')},{player.get('z')}), "
                        f"wanted ({scene['x']},{scene['z']})")
                if state.get("script") is not None:
                    problems.append(f"a script is running: {state.get('script')}")
                if state.get("message_waiting"):
                    problems.append("a message box is open")
                if scene.get("menu") and state.get("field_ready") is not False:
                    # The protocol has no menu-open flag. A running field
                    # task with no script and no message is the X menu.
                    problems.append(
                        f"field_ready is {state.get('field_ready')}, wanted False "
                        "while the X menu is open")
        if state.get("signpost_active"):
            problems.append("a signpost is showing")
        if image.get("sample_stdev", 99) < 2 or image.get("sample_mean", 99) < 5:
            problems.append(f"image looks blank or black: {image}")

        # Fixed teardown after the screenshot, so neither the shot's frame
        # nor frames_for_scene includes it. Only run it when the thing it
        # dismisses is actually open: pressing A at an idle field in front
        # of the NPC would start the dialogue again.
        teardown = None
        if scene.get("talk") and state.get("message_waiting"):
            teardown = DIALOGUE_TEARDOWN
        elif scene.get("menu") and state.get("app") == "field" and state.get("field_ready") is False:
            teardown = MENU_TEARDOWN
        if teardown:
            try:
                for key, frames in teardown:
                    self.sess.press([key], frames=KEY_PRESS_FRAMES)
                    self.sess.step(frames)
                after = self.sess.state()
                detail["teardown"] = {
                    "keys": [key for key, _ in teardown],
                    "frames": sum(KEY_PRESS_FRAMES + frames for _, frames in teardown),
                    "frame_after": after.get("frame"),
                    "field_idle": is_field_idle(after),
                }
                if not detail["teardown"]["field_idle"]:
                    problems.append(f"teardown left the field busy: {slim_state(after)}")
            except Exception as exc:
                problems.append(f"teardown failed: {exc}")

        shot = {
            "file": image["file"],
            "scene": scene["id"],
            "scene_index": index,
            "scene_set": "original" if index <= ORIGINAL_SCENE_COUNT else "appended",
            "time": self.time_name,
            "map": scene["map"],
            "x": scene["x"], "z": scene["z"], "dir": scene["dir"],
            "note": scene["note"],
            "rtc": self.rtc,
            "seed": self.args.seed,
            "env": self.env(),
            "frame": state.get("frame"),
            "frames_for_scene": (state["frame"] - frame_before)
                if state.get("frame") is not None and frame_before is not None else None,
            "process_attempt": self.process["attempt"],
            "status": "failed" if problems else "ok",
            "problems": problems,
            "detail": detail,
            "state": slim_state(state),
            "render": render,
            "perf": perf_reply.get("perf"),
            "image": image,
        }
        self.process["scenes"].append(scene["id"])
        return shot

    def run(self):
        try:
            self.start_process()
        except Exception as exc:
            for scene in self.scenes:
                self.failures.append({"time": self.time_name, "scene": scene["id"],
                                      "error": f"process failed to start: {exc}"})
            self.close_process(reason="start failed")
            return
        for position, scene in enumerate(self.scenes):
            if self.sess is None:
                # The previous scene left the game unusable. A fresh process
                # keeps the rest of the run; its frame numbers restart, which
                # the manifest shows through process_attempt.
                print(f"  restarting {self.time_name} process before {scene['id']}", flush=True)
                try:
                    self.start_process()
                except Exception as exc:
                    self.failures.append({"time": self.time_name, "scene": scene["id"],
                                          "error": f"restart failed: {exc}"})
                    self.close_process(reason="restart failed")
                    continue
            try:
                shot = self.capture(scene)
            except Exception as exc:
                self.failures.append({"time": self.time_name, "scene": scene["id"],
                                      "error": str(exc)})
                print(f"  FAIL {self.time_name} {scene['id']}: {exc}", flush=True)
                if not recover(self.sess):
                    self.close_process(reason=f"unrecoverable after {scene['id']}")
                continue
            self.shots.append(shot)
            mark = "ok  " if shot["status"] == "ok" else "FAIL"
            print(f"  {mark} {shot['file']} frame={shot['frame']}"
                  + (f" -- {'; '.join(shot['problems'])}" if shot["problems"] else ""),
                  flush=True)
            if shot["status"] != "ok":
                self.failures.append({"time": self.time_name, "scene": scene["id"],
                                      "error": "; ".join(shot["problems"]),
                                      "file": shot["file"]})
                # Dialogue used to be exempt because it ended the list. Its
                # teardown should leave an idle field now, and recover()
                # costs no frames when it has.
                if not recover(self.sess):
                    self.close_process(reason=f"unrecoverable after {scene['id']}")
            elif scene.get("battle") and position + 1 < len(self.scenes):
                # Battle is last today. If a later addition ever follows it,
                # that scene gets a fresh process instead of a warp that the
                # battle would refuse.
                self.close_process(reason="battle is terminal; later scenes restart")
        self.close_process()


def parse_window(text):
    if text in ("default", "none", ""):
        return None
    try:
        width, height = (int(part) for part in text.lower().split("x", 1))
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"window must look like 2048x1152 or be 'default', not {text!r}")
    return width, height


def select_scenes(tokens):
    """Scene ids in canonical order; a token matches an id it appears in."""
    if not tokens:
        return list(SCENES)
    chosen = []
    for token in tokens:
        matches = [s for s in SCENES if token == s["id"] or token in s["id"]]
        if not matches:
            raise SystemExit(
                f"no scene matches {token!r}; ids are "
                + ", ".join(s["id"] for s in SCENES))
        for scene in matches:
            if scene not in chosen:
                chosen.append(scene)
    return [s for s in SCENES if s in chosen]


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="Output directory for PNGs and manifest.json")
    ap.add_argument("--label", help="Run label for the manifest (default: output directory name)")
    ap.add_argument("--remaster", choices=("0", "1"), default="0",
                    help="SIM_FX_REMASTER value; harmless before the feature exists")
    ap.add_argument("--times", default=",".join(TIMES),
                    help="Comma-separated subset of day,golden,twilight,night")
    ap.add_argument("--scenes", default="",
                    help="Comma-separated scene ids or id substrings, e.g. jubilife,route218_fountain")
    ap.add_argument("--build-dir", default="/tmp/dp-build/build_macos",
                    help="Built tree containing `main` (default: %(default)s)")
    ap.add_argument("--window", type=parse_window, default=(2048, 1152),
                    help="WindowWidth x WindowHeight, or 'default' for the engine's 1024x576 wide window")
    ap.add_argument("--scale", type=int, default=4, help="InternalResolutionScale (default: 4)")
    ap.add_argument("--seed", type=int, default=12345)
    ap.add_argument("--save", default=None,
                    help="Save to import (default: repro_lib's eterna_forest_grass.sav)")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VALUE",
                    help="Extra game env, repeatable; overrides the FX defaults but not --remaster")
    ap.add_argument("--keep-bmp", action="store_true", help="Keep the raw BMP next to each PNG")
    ap.add_argument("--list-scenes", action="store_true", help="Print the scene table and exit")
    args = ap.parse_args(argv)

    if args.list_scenes:
        for i, s in enumerate(SCENES, 1):
            print(f"{i:02d} {s['id']:<24} {s['map']} ({s['x']},{s['z']}) {s['dir']}"
                  f"  {','.join(s['times'])}"
                  + (f"  talk {s['talk']}" if s.get("talk") else "")
                  + ("  menu" if s.get("menu") else "")
                  + ("  battle" if s.get("battle") else ""))
        return 0
    if not args.out:
        ap.error("--out is required unless --list-scenes is given")

    args.out = os.path.abspath(args.out)
    args.build_dir = os.path.abspath(os.path.expanduser(args.build_dir))
    args.label = args.label or os.path.basename(args.out.rstrip(os.sep))
    times = [t.strip() for t in args.times.split(",") if t.strip()]
    unknown = [t for t in times if t not in TIMES]
    if unknown:
        ap.error(f"unknown times {unknown}; choose from {list(TIMES)}")
    times = [t for t in TIMES if t in times]  # canonical order, whatever the user typed
    scenes = select_scenes([s.strip() for s in args.scenes.split(",") if s.strip()])

    # ReproSession inherits the shell environment, so a stray SIM_FX_* export
    # would silently change the baseline. Drop inherited SIM_* wholesale;
    # everything the run needs is set explicitly below.
    stripped = sorted(k for k in os.environ if k.startswith("SIM_"))
    for key in stripped:
        del os.environ[key]

    extra_env = dict(FX_ENV)
    for item in args.env:
        if "=" not in item:
            ap.error(f"--env needs KEY=VALUE, not {item!r}")
        key, value = item.split("=", 1)
        extra_env[key] = value
    extra_env["SIM_FX_REMASTER"] = args.remaster

    binary = os.path.join(args.build_dir, "main")
    if not os.path.exists(binary):
        raise SystemExit(f"{binary} not found; build first or pass --build-dir")
    os.makedirs(args.out, exist_ok=True)

    plan = {t: [s for s in scenes if t in s["times"]] for t in times}
    plan = {t: s for t, s in plan.items() if s}
    if not plan:
        raise SystemExit("the --times/--scenes selection is empty")
    print(f"label={args.label} remaster={args.remaster} window={args.window or 'default'} "
          f"scale={args.scale} shots={sum(len(s) for s in plan.values())} -> {args.out}",
          flush=True)

    started = time.time()
    processes, shots, failures = [], [], []
    for time_name, time_scenes in plan.items():
        print(f"=== {time_name} ({TIMES[time_name]}), {len(time_scenes)} scenes ===",
              flush=True)
        run = TimeRun(args, time_name, time_scenes, extra_env)
        run.run()
        processes += run.processes
        shots += run.shots
        failures += run.failures
        for process in run.processes:
            print(f"  {time_name} attempt {process['attempt']}: "
                  f"{process.get('runtime_seconds')}s "
                  f"(boot {process.get('boot_seconds')}s), "
                  f"perf median {process.get('perf_median_of_shots')}", flush=True)

    manifest = {
        "schema": 1,
        "label": args.label,
        "remaster": args.remaster,
        "build_dir": args.build_dir,
        "binary": {"path": binary, "bytes": os.path.getsize(binary),
                   "sha256": sha256_of(binary),
                   "mtime": time.strftime("%Y-%m-%dT%H:%M:%S",
                                          time.localtime(os.path.getmtime(binary)))},
        "save": os.path.abspath(args.save) if args.save else repro_lib.DEFAULT_SAVE,
        "seed": args.seed,
        "layout": "wide",
        "resolution_scale": args.scale,
        "window": list(args.window) if args.window else "default (1024x576 wide)",
        "config": {
            "sim_config.ini": {"InternalResolutionScale": args.scale, "ScreenLayout": "wide",
                               **({"WindowWidth": args.window[0], "WindowHeight": args.window[1]}
                                  if args.window else {})},
            "sim_config_prj.ini": {"OverworldCinematics": "false"},
        },
        "frame_budget": {"warp_step": WARP_STEP_FRAMES, "extra_step": EXTRA_STEP_FRAMES,
                         "dialogue_step": DIALOGUE_STEP_FRAMES,
                         "dialogue_poll": DIALOGUE_POLL_FRAMES,
                         "key_press": KEY_PRESS_FRAMES, "menu_step": MENU_STEP_FRAMES,
                         "battle_poll": BATTLE_POLL_FRAMES, "battle_step": BATTLE_STEP_FRAMES,
                         "dialogue_teardown": sum(KEY_PRESS_FRAMES + f for _, f in DIALOGUE_TEARDOWN),
                         "menu_teardown": sum(KEY_PRESS_FRAMES + f for _, f in MENU_TEARDOWN)},
        "scene_order": {
            "original_scenes": [s["id"] for s in SCENES[:ORIGINAL_SCENE_COUNT]],
            "appended_scenes": [s["id"] for s in SCENES[ORIGINAL_SCENE_COUNT:]],
            "note": ("Golden (17:30) is a new process, so it does not move any "
                     "day/twilight/night shot. Scenes added to existing times "
                     "append after the original fifteen rather than inserting "
                     "among them, and the dialogue teardown runs after the "
                     "dialogue screenshot, so a full run keeps every original "
                     "day/twilight/night shot on its original frame. Twilight "
                     "gained no scenes at all. Battle is terminal in its process."),
        },
        "neutralized": {"flags": NEUTRALIZE_FLAGS, "vars": NEUTRALIZE_VARS},
        "stripped_inherited_env": stripped,
        "selection": {"times": times, "scenes": [s["id"] for s in scenes]},
        "runtime_seconds": round(time.time() - started, 2),
        "processes": processes,
        "shots": shots,
        "failures": failures,
        "summary": {"shots": len(shots),
                    "ok": sum(1 for s in shots if s["status"] == "ok"),
                    "failed": len(failures)},
    }
    manifest_path = os.path.join(args.out, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    print(f"\n{manifest['summary']['ok']}/{len(shots)} shots ok, {len(failures)} failures, "
          f"{manifest['runtime_seconds']}s total; manifest at {manifest_path}")
    for failure in failures:
        print(f"  FAIL {failure['time']} {failure['scene']}: {failure['error']}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
