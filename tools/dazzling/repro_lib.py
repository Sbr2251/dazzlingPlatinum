#!/usr/bin/env python3
"""Reusable stdlib-only headless repro and assertion library for Dazzling Platinum.

Wraps the SIM_CONTROL=stdio lockstep protocol (docs/headless_protocol.md) in a
ReproSession context manager so repro scripts and regression checks share the
same boot, warp, walk, screenshot, and billboard/VRAM health-check plumbing.
"""

import json
import os
import select
import shutil
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
DEFAULT_SAVE = os.path.join(
    REPO_ROOT, "tools", "dazzling", "test", "fixtures", "eterna_forest_grass.sav"
)

TITLE_STEPS = (
    [{"step": 900}]
    + [{"press": "A", "frames": 10}, {"step": 290}] * 8
    + [{"step": 600}]
)

SKIP_ENTRIES = (
    "save.bin",
    "save-backups",
    "build.ninja",
    "compile_commands.json",
    "sim_config.ini",
    "sim_config_prj.ini",
)

DIR_TO_KEY = {
    "UP": "UP",
    "DOWN": "DOWN",
    "LEFT": "LEFT",
    "RIGHT": "RIGHT",
    "NORTH": "UP",
    "SOUTH": "DOWN",
    "WEST": "LEFT",
    "EAST": "RIGHT",
    "DIR_NORTH": "UP",
    "DIR_SOUTH": "DOWN",
    "DIR_WEST": "LEFT",
    "DIR_EAST": "RIGHT",
}

# In ov5_021EDEB4, field object billboards are positioned at object pos_fx with
# z += 6 * FX32_ONE (24576). One grid tile is 16 * FX32_ONE (65536).
FX32_ONE = 4096
PLAYER_BB_Z_OFFSET = 6 * FX32_ONE
PLAYER_BB_X_TOL = 4 * FX32_ONE       # 16384 (0.25 tile)
PLAYER_BB_Z_MIN = -4 * FX32_ONE      # -16384 (allows exact pos_fx too)
PLAYER_BB_Z_MAX = 10 * FX32_ONE      # +40960 (24576 +/- 16384; rejects 1-tile NPCs)


class ReproError(RuntimeError):
    """Protocol, process, or environment failure in a ReproSession."""


def detect_build_dir(repo_root=REPO_ROOT):
    """Auto-detect build_macos_release or build_macos under repo_root."""
    for candidate in ("build_macos_release", "build_macos"):
        path = os.path.join(repo_root, candidate)
        if os.path.exists(os.path.join(path, "main")):
            return path
    raise ReproError(
        "could not find build_macos_release/main or build_macos/main under "
        f"{repo_root}; pass build_dir explicitly or build first"
    )


def _normalize_direction(direction):
    key = DIR_TO_KEY.get(str(direction).upper())
    if not key:
        raise ValueError(f"unsupported walk direction: {direction!r}")
    return key


class ReproSession:
    """Context manager driving a headless Dazzling Platinum process over stdio."""

    def __init__(
        self,
        build_dir=None,
        save=None,
        layout="wide",
        renderer="gpu",
        cine=True,
        out_dir=None,
        extra_env=None,
        seed=12345,
        rtc="2026-01-02T12:00:00",
        resolution_scale=2,
        keep_run_dir=False,
        mark=None,
        marks_dir=None,
    ):
        self.build_dir = os.path.abspath(build_dir) if build_dir else detect_build_dir()
        if not os.path.exists(os.path.join(self.build_dir, "main")):
            raise ReproError(f"game binary not found: {os.path.join(self.build_dir, 'main')}")

        # A marked moment (tools/dazzling/mark.py): its save, clock, layout
        # and settings are the session's, so a test starts where the player
        # stood. Explicit arguments still win where they can.
        self.mark = None
        if mark is not None:
            import mark as mark_mod
            self._mark_mod = mark_mod
            self.mark = mark_mod.resolve(str(mark), marks_dir) if not isinstance(mark, dict) else mark
            save_info = (self.mark.get("game") or {}).get("save") or {}
            if save is None and save_info.get("present"):
                save = os.path.join(self.mark["_dir"], "save.sav")
            rtc = save_info.get("clock") or (self.mark.get("game") or {}).get("clock") or rtc
            renderer = (self.mark.get("display") or {}).get("renderer") or renderer
        if save is None:
            self.save = DEFAULT_SAVE if self.mark is None else None
        elif save:
            self.save = os.path.abspath(os.path.expanduser(save))
        else:
            self.save = None

        self.layout = layout
        self.renderer = renderer
        self.cine = bool(cine)
        self.out_dir = os.path.abspath(out_dir) if out_dir else None
        self.extra_env = dict(extra_env or {})
        self.seed = str(seed)
        self.rtc = rtc
        self.resolution_scale = int(resolution_scale)
        self.keep_run_dir = bool(keep_run_dir)

        self.run_dir = None
        self.stderr_path = None
        self._stderr = None
        self.proc = None
        self._auto_out_dir = None

    def start(self):
        if self.proc is not None:
            return self
        if self.out_dir:
            os.makedirs(self.out_dir, exist_ok=True)

        self.run_dir = tempfile.mkdtemp(prefix="dz-repro-")
        for entry in os.listdir(self.build_dir):
            if (
                entry in SKIP_ENTRIES
                or entry.startswith(("meson-", "save.bin"))
                or entry.endswith((".p", ".log"))
            ):
                continue
            os.symlink(
                os.path.join(self.build_dir, entry),
                os.path.join(self.run_dir, entry),
            )

        if self.mark is not None:
            self._mark_mod.write_configs(self.mark, self.run_dir)
        else:
            with open(os.path.join(self.run_dir, "sim_config.ini"), "w", encoding="utf-8") as f:
                f.write("[General]\n")
                f.write(f"InternalResolutionScale={self.resolution_scale}\n")
                if self.layout:
                    f.write(f"ScreenLayout={self.layout}\n")

            with open(os.path.join(self.run_dir, "sim_config_prj.ini"), "w", encoding="utf-8") as f:
                f.write("[General]\n")
                f.write(f"OverworldCinematics={'true' if self.cine else 'false'}\n")

        env = dict(os.environ)
        env.update(
            {
                "SIM_CONTROL": "stdio",
                "SIM_HEADLESS": "1",
                "SIM_MAC_BACKGROUND_APP": "1",
                "SDL_MAC_BACKGROUND_APP": "1",
                "SIM_FIXED_RTC": self.rtc,
                "SIM_SEED": self.seed,
                "SIM_SAVE_PATH": os.path.join(self.run_dir, "save.bin"),
                "SIM_FX_CINE": "1" if self.cine else "0",
            }
        )
        if self.mark is not None:
            env.update(self._mark_mod.session_env(self.mark))
            env["SIM_BOOT_DIRECT_SAVE"] = "1"
            if "SIM_FX_CINE" not in (self.mark.get("env") or {}):
                env.pop("SIM_FX_CINE", None)
        if self.renderer:
            env["SIM_RENDERER"] = self.renderer
        env.update(self.extra_env)

        self.stderr_path = os.path.join(self.run_dir, "game.stderr.log")
        self._stderr = open(self.stderr_path, "wb")
        self.proc = subprocess.Popen(
            ["./main"],
            cwd=self.run_dir,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr,
            text=True,
            bufsize=1,
        )
        return self

    def close(self):
        if self.proc is not None:
            try:
                if self.proc.poll() is None:
                    self.cmd({"cmd": "quit"}, timeout=10)
            except Exception:
                pass
            try:
                self.proc.wait(timeout=10)
            except Exception:
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
                except Exception:
                    pass
            self.proc = None

        if self._stderr is not None:
            try:
                self._stderr.close()
            except Exception:
                pass
            self._stderr = None

        if self.run_dir:
            if self.out_dir and self.stderr_path and os.path.exists(self.stderr_path):
                try:
                    shutil.copy(self.stderr_path, os.path.join(self.out_dir, "game.stderr.log"))
                except OSError:
                    pass
            if not self.keep_run_dir:
                shutil.rmtree(self.run_dir, ignore_errors=True)
            self.run_dir = None

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def stderr_tail(self, lines=25):
        if not self.stderr_path or not os.path.exists(self.stderr_path):
            return ""
        try:
            if self._stderr:
                self._stderr.flush()
            with open(self.stderr_path, "r", encoding="utf-8", errors="replace") as f:
                return "\n".join(f.read().splitlines()[-lines:])
        except OSError:
            return ""

    def cmd(self, obj, timeout=None):
        """Send one JSON protocol command and return its parsed reply."""
        if self.proc is None:
            raise ReproError("ReproSession is not started; use as a context manager or call start()")
        if self.proc.poll() is not None:
            raise ReproError(
                f"game exited with code {self.proc.returncode} before {obj}\n"
                f"{self.stderr_tail()}"
            )
        frames = obj.get("frames", 0) or 0
        if timeout is None:
            timeout = max(120, frames / 10 + 120)
        line = json.dumps(obj)
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        ready, _, _ = select.select([self.proc.stdout], [], [], timeout)
        if not ready:
            raise ReproError(
                f"no reply to {line} within {timeout:.0f}s\n{self.stderr_tail()}"
            )
        reply = self.proc.stdout.readline()
        if not reply:
            raise ReproError(
                f"game closed stdout (exit {self.proc.poll()}) after {line}\n"
                f"{self.stderr_tail()}"
            )
        return json.loads(reply)

    def step(self, frames=1, until=None):
        req = {"cmd": "step", "frames": int(frames)}
        if until is not None:
            req["until"] = until
        return self.cmd(req)

    def press(self, keys, frames=6, until=None):
        if isinstance(keys, str):
            key_list = [keys]
        else:
            key_list = list(keys)
        req = {"cmd": "press", "keys": key_list, "frames": int(frames)}
        if until is not None:
            req["until"] = until
        return self.cmd(req)

    def set_var(self, name, value):
        r = self.cmd({"cmd": "set_var", "name": str(name), "value": int(value)})
        if not r.get("ok"):
            raise ReproError(f"set_var({name!r}, {value!r}) failed: {r}")
        return r

    def set_flag(self, name, value):
        r = self.cmd({"cmd": "set_flag", "name": str(name), "value": bool(value)})
        if not r.get("ok"):
            raise ReproError(f"set_flag({name!r}, {value!r}) failed: {r}")
        return r

    def state(self, vars=None, flags=None, bag=None, memory=False, perf=False):
        req = {"cmd": "state"}
        if vars:
            req["vars"] = list(vars)
        if flags:
            req["flags"] = list(flags)
        if bag:
            req["bag"] = list(bag)
        if memory:
            req["memory"] = True
        if perf:
            req["perf"] = True
        return self.cmd(req)

    def mark_moment(self, folder, note=None):
        """Mark this moment into folder; the reply waits for every file."""
        req = {"cmd": "mark", "dir": os.path.abspath(folder)}
        if note:
            req["note"] = note
        reply = self.cmd(req)
        if not reply.get("ok"):
            raise ReproError(f"mark_moment({folder!r}) failed: {reply}")
        return reply

    def objects(self):
        return self.cmd({"cmd": "objects"})

    def inspect(self, what):
        r = self.cmd({"cmd": "inspect", "what": str(what)})
        if not r.get("ok"):
            raise ReproError(f"inspect({what!r}) failed: {r}")
        return r

    def memory(self):
        r = self.cmd({"cmd": "memory"})
        if not r.get("ok"):
            raise ReproError(f"memory() failed: {r}")
        return r

    def settle(self, frames=600, chunk=20):
        """Step until the field is idle (no script, no message/signpost) or frames run out."""
        steps = max(1, int(frames) // int(chunk))
        for _ in range(steps):
            st = self.state()
            if (
                st.get("app") == "field"
                and st.get("script") is None
                and not st.get("message_waiting")
                and not st.get("signpost_active")
            ):
                return st
            self.step(chunk)
        return self.state()

    def boot_to_field(self):
        """Import save (if configured), advance past title/Continue/Journal, and settle on field."""
        if self.save:
            if not os.path.exists(self.save):
                raise ReproError(f"save file not found: {self.save}")
            r = self.cmd({"cmd": "import_save", "path": self.save})
            if not r.get("ok"):
                raise ReproError(f"import_save({self.save!r}) failed: {r}")

        if self.mark is not None:
            # Direct boot loads the save the way Continue would; no title
            # presses, because those A presses would land in the field.
            for _ in range(360):
                st = self.state()
                if st.get("app") == "field" and st.get("field_ready"):
                    return st
                if st.get("app") == "field" and st.get("player") and _ > 60:
                    return st
                self.step(20)
            raise ReproError(f"the mark did not reach the field: {self.state()}")

        for s in TITLE_STEPS:
            if "press" in s:
                self.press([s["press"]], frames=s.get("frames", 1))
            elif "step" in s:
                self.step(s["step"])

        # Continue opens the Journal first when the save has one; press B until
        # the player object is active on the field.
        for _ in range(120):
            st = self.state()
            if st.get("app") == "field" and st.get("player"):
                break
            self.press(["B"], frames=10)
            self.step(50)

        st = self.state()
        if st.get("app") != "field" or not st.get("player"):
            raise ReproError(f"failed to reach field after boot: {st}")
        return self.settle(frames=2400)

    def warp(self, map_name, x, z, dir="DIR_NORTH", settle_frames=240):
        """Warp to (map_name, x, z, dir), retrying briefly if a field task is finishing."""
        req = {
            "cmd": "warp",
            "map": str(map_name),
            "x": int(x),
            "z": int(z),
            "dir": str(dir),
        }
        last_reply = None
        for _ in range(30):
            last_reply = self.cmd(req)
            if last_reply.get("ok"):
                break
            self.press(["A"], frames=10)
            self.step(120)
        if not last_reply or not last_reply.get("ok"):
            raise ReproError(f"warp({map_name}, {x}, {z}, {dir}) failed: {last_reply}")
        if settle_frames > 0:
            self.step(settle_frames)
        return self.settle()

    def walk(self, direction, tiles=1, hold_frames=16, settle_frames=4):
        """Walk in `direction` for `tiles` step cycles and return the resulting state."""
        key = _normalize_direction(direction)
        for _ in range(int(tiles)):
            self.press([key], frames=hold_frames)
            if settle_frames > 0:
                self.step(settle_frames)
        return self.state()

    def screenshot(self, name, png=True):
        """Capture a BMP screenshot (and PNG via sips on macOS when png=True)."""
        if os.path.isabs(name):
            base, ext = os.path.splitext(name)
            bmp = name if ext.lower() == ".bmp" else base + ".bmp"
            os.makedirs(os.path.dirname(bmp), exist_ok=True)
        else:
            dest_dir = self.out_dir
            if not dest_dir:
                if not self._auto_out_dir:
                    self._auto_out_dir = tempfile.mkdtemp(prefix="dz-repro-shots-")
                dest_dir = self._auto_out_dir
            os.makedirs(dest_dir, exist_ok=True)
            stem = name[:-4] if name.lower().endswith((".bmp", ".png")) else name
            bmp = os.path.join(dest_dir, stem + ".bmp")

        r = self.cmd({"cmd": "screenshot", "path": bmp})
        if not r.get("ok"):
            raise ReproError(f"screenshot({bmp!r}) failed: {r}")

        if png and shutil.which("sips"):
            png_path = os.path.splitext(bmp)[0] + ".png"
            conv = subprocess.run(
                ["sips", "-s", "format", "png", bmp, "--out", png_path],
                capture_output=True,
            )
            if conv.returncode == 0 and os.path.exists(png_path):
                return png_path
        return bmp

    # -- playing the game (see the play verbs at the end of this file)
    def path(self, target, avoid=None):
        """A walkable route from the game itself, without walking it."""
        return play_path(self, target, avoid=avoid)

    def go(self, target, **kwargs):
        """Walk to a tile, a person, an exit or a map, replanning as needed."""
        return play_go(self, target, **kwargs)

    def talk(self, localid, **kwargs):
        return play_talk(self, localid, **kwargs)

    def read(self, **kwargs):
        """Read dialogue through to the end, with every line shown."""
        return play_read(self, **kwargs)

    def fight(self, **kwargs):
        return play_fight(self, **kwargs)

    def until(self, condition, frames=600, **kwargs):
        """Step until the game says a condition holds, checked every frame."""
        if isinstance(condition, str) and ("=" in condition or " " in condition):
            condition = parse_play_condition(condition)
        return play_until(self, condition, frames=frames, **kwargs)

    def choose(self, index):
        return play_choose(self, index)

    def menu(self, name):
        return play_menu(self, name)

    def save_game(self):
        return play_save(self)

    def shot(self, name):
        return self.screenshot(name)

    def changes_begin(self, everything=False):
        return play_changes_begin(self, everything=everything)

    def report(self):
        """What changed since changes_begin(), ending that recording."""
        return play_report(self)

    def do(self, text):
        """Run a `do` line, as debug_repl.py does, and return its summary."""
        return play_do(self, text, shot=lambda name: self.screenshot(name))

    def assert_billboards_healthy(self, require_player=True):
        """Assert no OOB texture indices, no zero-texKey drawn billboards, and player drawn."""
        data = self.inspect("billboards").get("data") or {}
        billboards = data.get("billboards") or []
        oob_count = data.get("oob_count")
        if oob_count is None:
            oob_count = sum(1 for b in billboards if b.get("tex_oob"))
        zero_tex_count = data.get("zero_tex_count")
        if zero_tex_count is None:
            zero_tex_count = sum(
                1 for b in billboards if b.get("draw") and b.get("tex_addr") == 0
            )

        errors = []
        if oob_count != 0:
            bad = [b for b in billboards if b.get("tex_oob")]
            errors.append(f"oob_count={oob_count} (sample: {bad[:3]})")
        if zero_tex_count != 0:
            bad = [b for b in billboards if b.get("draw") and b.get("tex_addr") == 0]
            errors.append(f"zero_tex_count={zero_tex_count} (sample: {bad[:3]})")

        if require_player:
            st = self.state()
            player = st.get("player") or {}
            ppos = player.get("pos_fx")
            if not ppos or len(ppos) < 3:
                errors.append(f"player pos_fx unavailable in state: {st}")
            else:
                px, _, pz = ppos
                found = False
                for b in billboards:
                    if not b.get("draw"):
                        continue
                    bpos = b.get("pos_fx")
                    if not bpos or len(bpos) < 3:
                        continue
                    dx = abs(bpos[0] - px)
                    dz = bpos[2] - pz
                    if dx <= PLAYER_BB_X_TOL and PLAYER_BB_Z_MIN <= dz <= PLAYER_BB_Z_MAX:
                        found = True
                        break
                if not found:
                    errors.append(
                        f"no drawn billboard near player pos_fx={ppos} "
                        f"(drawn={data.get('drawn')}, count={data.get('count')}, "
                        f"truncated={data.get('truncated')})"
                    )

        if errors:
            raise AssertionError("billboard health check failed: " + "; ".join(errors))
        return data

    def assert_vram_healthy(self, min_tex_free=16384):
        """Assert sufficient free texture VRAM and zero OOM counters when reported."""
        mem = self.memory()
        vram = (mem.get("memory") or {}).get("vram") or {}
        tex_free = vram.get("tex_free")
        errors = []
        if tex_free is None or tex_free < min_tex_free:
            errors.append(f"tex_free={tex_free} < min_tex_free={min_tex_free}")
        for key in ("tex_oom", "pltt_oom", "pool_oom"):
            if key in vram and vram[key] != 0:
                errors.append(f"{key}={vram[key]} (expected 0)")
        if errors:
            raise AssertionError(
                "VRAM health check failed: " + "; ".join(errors) + f" (vram={vram})"
            )
        return vram


# ---------------------------------------------------------------- play verbs
# One way to play, shared by repro scripts, the scenario runner, the story
# tests and `debug_repl.py do`. The game finds the route and checks the
# conditions; these verbs press real keys, replan when the world moves, and
# always say why they stopped.
#
# A "session" here is anything with a cmd(dict) method, which is what lets
# the scenario runner's GameClient reuse the verbs without a second client.

import re as _re
import shlex as _shlex

PLAY_HELP = """\
Verbs for `do`, separated by ';'. Every line ends with where the player is,
what changed, what was said, and why it stopped if it stopped early.

  go 174 796                    walk to a tile, replanning around people
  go LOCALID_COUNTERPART        walk to someone (or across their counter)
  go map=MAP_HEADER_JUBILIFE_CITY   walk across the border, or to the exit
  go warp=2                     leave through exit 2; `exits` lists them
  go 174 796 keep-going         read dialogue and win battles on the way
  go 174 796 bold               don't detour around grass, trainers, triggers
  talk LOCALID_COUNTERPART      walk over, face them, press A
  read                          read dialogue through to the end, with its text
  fight                         win the current battle
  fight move=0                  fight it yourself with move slot 0 (or MOVE_EMBER)
  fight run                     run from a wild battle
  until map=MAP_HEADER_JUBILIFE_CITY max 600
                                wait until it holds; also player_free,
                                script_finished, message_waiting, in_battle,
                                battle_waiting, VAR_X>=31, FLAG_X, ITEM_X>=1,
                                tile=170,827, area=1,2,3,4, text="Alice",
                                object=LOCALID_X, object_gone=LOCALID_X,
                                music=SEQ_ROAD_A_D, joined with and/or
  choose 1                      pick the second entry of a choice menu
  menu bag                      open a start-menu entry (bag, party, save...)
  press A                       press keys (press A 10, press UP+B)
  step 120                      let frames pass
  save                          save in the game, from the field
  shot after                    screenshot named "after"
  report                        what changed since this line began, in full
  where                         where the player is and what is running
  exits                         this map's doors and exits
  warp MAP_HEADER_ROUTE_202 184 826   setup: jump to a map
  set VAR_ARC1_PROGRESS=11      setup: a variable, FLAG_X=true, or item=ITEM_X

Example: do mygame "go 170 827; talk LOCALID_COUNTERPART; read; fight; \\
  until map=MAP_HEADER_JUBILIFE_CITY max 600; shot after"
"""


def _pcmd(session, obj):
    """One protocol command, with refusals returned rather than raised."""
    req = dict(obj)
    req["_expect_error"] = True
    reply = session.cmd(req)
    if not isinstance(reply, dict):
        raise ReproError(f"the game answered {obj} with {reply!r}")
    return reply


def _pstate(session):
    return _pcmd(session, {"cmd": "state"})


def _place(state):
    player = state.get("player") or {}
    return state.get("map"), player.get("x"), player.get("z")


def pretty_map(name):
    if not name:
        return "nowhere"
    text = name.removeprefix("MAP_HEADER_").replace("_", " ").title()
    return _re.sub(r"\b(\d+)f\b", r"\1F", text).replace("B1f", "B1F").replace("B2f", "B2F")


def play_until(session, condition, frames=600, keys=None, touch=None):
    """Let frames pass until a condition holds, at most `frames` of them.

    The game checks the condition every frame, so this stops on the first
    frame where it is true and runs none at all when it already is. Keys or
    a touch can be held while waiting.
    """
    if touch is not None:
        req = {"cmd": "touch", "x": int(touch[0]), "y": int(touch[1])}
    elif keys:
        req = {"cmd": "press", "keys": [keys] if isinstance(keys, str) else list(keys)}
    else:
        req = {"cmd": "step"}
    req["frames"] = int(frames)
    req["until"] = condition
    reply = _pcmd(session, req)
    if not reply.get("ok"):
        return {"ok": False, "reason": "refused", "message": reply.get("error", "refused"),
                "met": False, "frames": 0, "state": _pstate(session)}
    detail = reply.get("until") or {}
    return {"ok": bool(detail.get("met")),
            "reason": "met" if detail.get("met") else "timeout",
            "message": (f"{', '.join(detail.get('true_parts') or []) or 'the condition'} held "
                        f"after {detail.get('frames', 0)} frames" if detail.get("met")
                        else f"still not true after {detail.get('frames', frames)} frames"
                        + (f" (true so far: {', '.join(detail['true_parts'])})"
                           if detail.get("true_parts") else "")),
            "met": bool(detail.get("met")), "frames": detail.get("frames", 0),
            "true_parts": detail.get("true_parts") or [], "state": _pstate(session)}


def play_path(session, target, avoid=None):
    """Ask the running game for a walkable route. See docs/headless_protocol.md."""
    req = {"cmd": "path"}
    req.update(_target_request(target))
    if avoid is not None:
        req["avoid"] = avoid
    return _pcmd(session, req)


def _target_request(target):
    if isinstance(target, dict):
        return dict(target)
    if isinstance(target, (tuple, list)) and len(target) == 2:
        return {"x": int(target[0]), "z": int(target[1])}
    if isinstance(target, int):
        return {"warp": target}
    text = str(target)
    if text.startswith("LOCALID_"):
        return {"localid": text}
    if text.startswith("MAP_HEADER_"):
        return {"map": text}
    raise ValueError(f"don't know how to walk to {target!r}; use (x, z), a LOCALID name, "
                     "a map name, a warp index, or a request dict")


def _interruption(state, session=None):
    if state.get("app") == "battle":
        return "battle"
    if state.get("script") is not None or state.get("message_waiting") or state.get("signpost_active"):
        return "script"
    # State names only the top task, so a script waiting under a heal or a
    # map change is invisible there. The game knows, and asking it with a
    # zero-frame condition costs no frames.
    if session is not None and state.get("app") == "field" and not state.get("field_ready"):
        reply = _pcmd(session, {"cmd": "step", "frames": 0, "until": "script_running"})
        if (reply.get("until") or {}).get("met"):
            return "script"
    return None


def play_go(session, target, max_frames=60000, keep_going=False, avoid=None, fight="win"):
    """Walk somewhere with real key presses, replanning as the world moves.

    Stops and says why when a script or a battle takes over, unless
    keep_going reads the dialogue and fights the battle and carries on.
    A target beyond the loaded chunks is walked toward and asked about
    again, and a tile on another map is reached through the exit that
    leads there.
    """
    request = _target_request(target)
    start = _pstate(session)
    started = start.get("frame", 0)
    walked = replans = blocked_streak = 0
    interruptions = []
    hazards = {"grass": [], "trainers": [], "triggers": []}
    seen_partial = {}

    def done(ok, reason, message, state=None, route=None):
        return {"ok": ok, "reason": reason, "message": message, "steps_walked": walked,
                "replans": replans, "interruptions": interruptions, "hazards": hazards,
                "route": route, "state": state or _pstate(session)}

    while True:
        state = _pstate(session)
        if state.get("frame", 0) - started > max_frames:
            return done(False, "timeout", f"gave up after {max_frames} frames", state)
        stop = _interruption(state, session)
        if stop:
            if not keep_going:
                # It was running before anyone asked for a route, so say
                # that and don't ask: a route from under a cutscene is
                # exactly the guess this verb won't make.
                return done(False, stop, "a battle is already running" if stop == "battle"
                            else "a script is already running", state)
            if keep_going:
                interruptions.append(stop)
                handled = play_fight(session, win=(fight == "win")) if stop == "battle" \
                    else play_read(session)
                if handled.get("reason") == "battle":
                    play_fight(session, win=(fight == "win"))
                    play_read(session)
                replans += 1
                continue
        route = play_path(session, request, avoid=avoid)
        if not route.get("ok"):
            return done(False, "refused", route.get("error", "the game refused the route"), state, route)
        if route.get("reason") == "other_map":
            via = route.get("via", -1)
            if via is None or via < 0:
                return done(False, "other_map", route.get("message", "that map isn't reachable from here"),
                            state, route)
            # Through the exit first, then the original target again.
            leg = play_go(session, {"warp": via}, max_frames=max_frames - (state.get("frame", 0) - started),
                          keep_going=keep_going, avoid=avoid, fight=fight)
            walked += leg["steps_walked"]
            interruptions.extend(leg["interruptions"])
            if not leg["ok"]:
                return done(False, leg["reason"], leg["message"], leg["state"], route)
            replans += 1
            continue
        for key in hazards:
            for item in (route.get("hazards") or {}).get(key) or []:
                if item not in hazards[key]:
                    hazards[key].append(item)
        steps = route.get("steps") or []
        if not steps:
            if route.get("found"):
                return done(True, "arrived", "already there", state, route)
            return done(False, route.get("reason", "blocked"),
                        route.get("message", "no way there"), state, route)
        if not route.get("found"):
            here = _place(state)
            seen_partial[here] = seen_partial.get(here, 0) + 1
            if seen_partial[here] > 3:
                return done(False, route.get("reason", "blocked"),
                            route.get("message", "no way there") + "; walking the partial route stopped helping",
                            state, route)

        outcome = None
        for step in steps:
            outcome = _walk_step(session, step, route)
            if outcome["walked"]:
                walked += 1
                blocked_streak = 0
            if outcome["kind"] != "ok":
                break
        state = _pstate(session)
        if outcome and outcome["kind"] in ("script", "battle"):
            interruptions.append(outcome["kind"])
            if not keep_going:
                return done(False, outcome["kind"],
                            "a battle began" if outcome["kind"] == "battle" else "a script started",
                            state, route)
            handled = play_fight(session, win=(fight == "win")) if outcome["kind"] == "battle" \
                else play_read(session)
            if handled.get("reason") == "battle":
                play_fight(session, win=(fight == "win"))
                play_read(session)
            replans += 1
            continue
        if outcome and outcome["kind"] == "blocked":
            blocked_streak += 1
            if blocked_streak > 10:
                return done(False, "blocked",
                            f"someone kept standing in the way at {_place(state)[1:]}, "
                            f"and ten replans didn't clear it", state, route)
            _pcmd(session, {"cmd": "step", "frames": 24})   # let them wander off
            replans += 1
            continue
        if outcome and outcome["kind"] == "map_changed":
            replans += 1
            if route.get("found") and outcome.get("last"):
                return done(True, "arrived", f"arrived in {pretty_map(state.get('map'))}", state, route)
            continue
        if route.get("found") and route.get("steps_truncated"):
            replans += 1
            continue
        if route.get("found"):
            # People move, so arriving next to where someone was isn't arriving.
            if "localid" in request or "object" in request:
                again = play_path(session, request, avoid=avoid)
                if again.get("ok") and again.get("found") and not again.get("steps"):
                    return done(True, "arrived", "arrived", state, again)
                if again.get("ok") and again.get("steps"):
                    replans += 1
                    continue
            return done(True, "arrived", "arrived", state, route)
        replans += 1


_UP_KEYS = {"DIR_NORTH": "UP", "DIR_SOUTH": "DOWN", "DIR_WEST": "LEFT", "DIR_EAST": "RIGHT"}


def _walk_step(session, step, route):
    """One tile, hop, door or exit, watched frame by frame by the game."""
    key, x, z, kind = step[0], int(step[1]), int(step[2]), (step[3] if len(step) > 3 else "walk")
    before = _pstate(session)
    map_before = before.get("map")
    last = route.get("steps") and list(step) == list(route["steps"][-1])
    if kind in ("door", "exit"):
        dest = (route.get("warp") or {}).get("to")
        condition = {"map": dest} if dest else {"not": {"map": map_before}}
        reply = _pcmd(session, {"cmd": "press", "keys": [key], "frames": 300,
                                "until": {"any": [condition, "in_battle"]}})
        _pcmd(session, {"cmd": "step", "frames": 600,
                        "until": {"any": ["player_free", "script_running", "message_waiting", "in_battle"]}})
        state = _pstate(session)
        stop = _interruption(state, session)
        if stop == "battle":
            return {"kind": "battle", "walked": True, "last": last}
        if state.get("map") != map_before:
            return {"kind": "script" if stop else "map_changed", "walked": True, "last": last}
        return {"kind": "blocked", "walked": False, "last": last}
    _pcmd(session, {"cmd": "press", "keys": [key], "frames": 140,
                    "until": {"any": [{"tile": [x, z]}, "in_battle", "script_running"]}})
    _pcmd(session, {"cmd": "step", "frames": 900,
                    "until": {"any": ["player_free", "script_running", "message_waiting", "in_battle"]}})
    state = _pstate(session)
    stop = _interruption(state, session)
    here = _place(state)
    if stop:
        return {"kind": stop, "walked": here[1:] == (x, z) or here[0] != map_before, "last": last}
    if here[0] != map_before:
        return {"kind": "map_changed", "walked": True, "last": last}
    if here[1:] != (x, z):
        return {"kind": "blocked", "walked": False, "last": last}
    return {"kind": "ok", "walked": True, "last": last}


def _texts_of(report):
    out = []
    for item in ((report.get("changes") or {}).get("texts") or []):
        out.append(item["text"] if isinstance(item, dict) else item)
    return out


def play_changes_begin(session, everything=False):
    return _pcmd(session, {"cmd": "changes", "action": "begin", "everything": bool(everything)})


def play_report(session, recording=None):
    """What changed since a begin, ending that recording and no other."""
    req = {"cmd": "changes", "action": "report"}
    if recording is not None:
        req["id"] = recording
    return _pcmd(session, req)


class _Recording:
    """One change recording, unwound whatever the verb inside it does.

    A verb that raises used to leave its recorder open. Four of those and
    the game refused every later begin, nobody looked at the refusal, and
    a long session reported "Changed: nothing" while things were changing.
    The id matters as much as the finally: report and cancel name this
    recording, so neither can end one some other verb began.
    """

    def __init__(self, session, everything=False):
        self.session = session
        reply = play_changes_begin(session, everything=everything)
        self.id = reply.get("id") if reply.get("ok") else None
        self.error = None if reply.get("ok") else reply.get("error", "the game wouldn't start a recording")
        self.done = self.id is None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def require(self):
        if self.error:
            raise ReproError(f"couldn't record what changed: {self.error}")
        return self

    def report(self):
        reply = play_report(self.session, recording=self.id)
        # Only a report the game accepted ended it; a refusal leaves the
        # finally to cancel it by id.
        self.done = bool(reply.get("ok"))
        return reply

    def close(self):
        if self.done:
            return
        self.done = True
        try:
            _pcmd(self.session, {"cmd": "changes", "action": "cancel", "id": self.id})
        except Exception:
            pass   # the game itself is gone; there's nothing left to unwind


def play_read(session, max_frames=40000, keys="A"):
    with _Recording(session).require() as recording:
        return _play_read(session, recording, max_frames=max_frames, keys=keys)


def _play_read(session, recording, max_frames=40000, keys="A"):
    """Read through dialogue and cutscenes, returning every line shown.

    The text comes from the game's own printer, so lines that come and go
    between commands aren't lost the way polling the message box lost them.
    Stops when control returns, when a battle begins, or when the budget
    runs out.
    """
    started = _pstate(session).get("frame", 0)
    reason, message = "done", "control is back"
    while True:
        state = _pstate(session)
        if state.get("frame", 0) - started > max_frames:
            reason, message = "timeout", f"the script was still running after {max_frames} frames"
            break
        if state.get("app") == "battle":
            reason, message = "battle", "a battle began"
            break
        if state.get("app") == "field" and state.get("field_ready") and state.get("script") is None \
                and not state.get("message_waiting") and not state.get("signpost_active"):
            # One more look: an entry script can arm a frame after the map does.
            _pcmd(session, {"cmd": "step", "frames": 20,
                            "until": {"any": ["script_running", "message_waiting", "in_battle"]}})
            state = _pstate(session)
            if state.get("app") == "field" and state.get("field_ready") and state.get("script") is None \
                    and not state.get("message_waiting") and not state.get("signpost_active"):
                break
            continue
        if state.get("message_waiting") or state.get("signpost_active"):
            _pcmd(session, {"cmd": "press", "keys": [keys], "frames": 8})
            _pcmd(session, {"cmd": "step", "frames": 14})
        else:
            reply = _pcmd(session, {"cmd": "step", "frames": 240,
                                    "until": {"any": ["message_waiting", "player_free", "in_battle"]}})
            if not (reply.get("until") or {}).get("met") or not (reply.get("until") or {}).get("frames"):
                # Menus a script opens don't set the message flag, and a
                # message under a child task (a heal, say) isn't in state at
                # all: the condition holds on frame zero, and without this
                # press the loop would spin without the game moving.
                _pcmd(session, {"cmd": "press", "keys": [keys], "frames": 6})
                _pcmd(session, {"cmd": "step", "frames": 20})
    report = recording.report()
    return {"ok": reason == "done", "reason": reason, "message": message,
            "texts": _texts_of(report), "changes": report, "state": _pstate(session)}


def play_fight(session, win=True, moves=None, run=False, max_frames=60000):
    with _Recording(session).require() as recording:
        return _play_fight(session, recording, win=win, moves=moves, run=run, max_frames=max_frames)


def _play_fight(session, recording, win=True, moves=None, run=False, max_frames=60000):
    """Finish a battle: win it outright, choose moves yourself, or run.

    `moves` is a move slot, a MOVE_ name, or a list taken one turn at a
    time, with the last entry repeated. The reply carries the battle and
    everything it changed.
    """
    if moves is not None:
        win = False
    plan = list(moves) if isinstance(moves, (list, tuple)) else [moves] if moves is not None else [0]
    started = _pstate(session).get("frame", 0)
    turn = 0
    saw_battle = False
    queued = was_waiting = faint_queued = False
    reason, message = "no_battle", "there's no battle running"

    def queue():
        nonlocal turn
        if run:
            req = {"cmd": "battle_decide", "battler": 0, "action": "run"}
        else:
            choice = plan[min(turn, len(plan) - 1)]
            req = {"cmd": "battle_decide", "battler": 0, "action": "move", "target": 1}
            if isinstance(choice, int):
                req["move_index"] = choice
            else:
                req["move"] = str(choice)
        _pcmd(session, req)
        turn += 1

    while True:
        state = _pstate(session)
        if state.get("frame", 0) - started > max_frames:
            reason, message = "timeout", f"the battle was still running after {max_frames} frames"
            break
        if state.get("app") != "battle":
            if saw_battle:
                reason, message = "done", "the battle is over"
            break
        saw_battle = True
        if win:
            _pcmd(session, {"cmd": "win_current_battle"})
            _pcmd(session, {"cmd": "press", "keys": ["A"], "frames": 8})
            _pcmd(session, {"cmd": "step", "frames": 36})
            continue
        battle = state.get("battle") or {}
        if not queued:
            # One decision ahead, always: a trainer's "will you switch?"
            # prompt comes before the command menu, and a queued move is
            # what answers it with No.
            queue()
            queue()
            queued = True
        mine = next((b for b in battle.get("battlers") or [] if b.get("battler") == 0), None)
        if mine and mine.get("hp") == 0 and not faint_queued:
            alive = next((i for i, m in enumerate(state.get("party") or [])
                          if m.get("hp", 0) > 0), None)
            if alive is not None:
                _pcmd(session, {"cmd": "battle_decide", "battler": 0,
                                "action": "switch", "party_slot": alive})
                faint_queued = True
        if mine and mine.get("hp", 0) > 0:
            faint_queued = False
        if battle.get("waiting") and not was_waiting:
            queue()
        was_waiting = bool(battle.get("waiting"))
        # Not script_running: the field script that started this battle is
        # suspended under it the whole time, so that condition holds on
        # frame zero and the loop would spin without the game moving.
        reply = _pcmd(session, {"cmd": "step", "frames": 90,
                                "until": {"any": ["battle_waiting", {"not": "in_battle"}]}})
        if not (reply.get("until") or {}).get("met") or was_waiting:
            _pcmd(session, {"cmd": "press", "keys": ["A"], "frames": 8})
            _pcmd(session, {"cmd": "step", "frames": 24})
    if queued:
        # The spare decision must not fight the next battle.
        _pcmd(session, {"cmd": "battle_decide", "battler": 0, "action": "clear"})
    report = recording.report()
    battles = (report.get("changes") or {}).get("battles") or []
    if battles and reason == "done":
        last = battles[-1]
        who = last.get("trainer") or last.get('kind', 'battle')
        message = f"{who} battle {last.get('result', 'finished')} in {last.get('turns', 0)} turns"
    return {"ok": reason == "done", "reason": reason, "message": message, "battles": battles,
            "texts": _texts_of(report), "changes": report, "state": _pstate(session)}


def play_talk(session, localid, max_frames=60000, keep_going=False):
    """Walk to someone, face them and press A for real.

    Wandering people step away, so an empty A press means walking over
    again rather than giving up. `read` takes the conversation from here.
    """
    target = {"localid": localid} if isinstance(localid, str) else {"object": int(localid)}
    last = None
    for _attempt in range(6):
        last = play_go(session, target, max_frames=max_frames, keep_going=keep_going)
        if not last["ok"]:
            return last
        route = last.get("route") or {}
        face = route.get("face")
        state = _pstate(session)
        if face and _UP_KEYS.get((state.get("player") or {}).get("dir")) != face:
            _pcmd(session, {"cmd": "press", "keys": [face], "frames": 6})
            _pcmd(session, {"cmd": "step", "frames": 20})
        _pcmd(session, {"cmd": "press", "keys": ["A"], "frames": 8})
        _pcmd(session, {"cmd": "step", "frames": 180,
                        "until": {"any": ["script_running", "message_waiting", "in_battle"]}})
        state = _pstate(session)
        if _interruption(state, session):
            return {"ok": True, "reason": "talking", "message": f"{localid} is talking",
                    "steps_walked": last["steps_walked"], "state": state, "route": route}
        _pcmd(session, {"cmd": "step", "frames": 20})
    return {"ok": False, "reason": "no_response",
            "message": f"{localid} never answered; they may have no script, or they keep wandering off",
            "state": _pstate(session), "route": (last or {}).get("route")}


def play_choose(session, index):
    """Pick an entry of the choice menu that's open, counting from zero."""
    for _ in range(int(index)):
        _pcmd(session, {"cmd": "press", "keys": ["DOWN"], "frames": 6})
        _pcmd(session, {"cmd": "step", "frames": 14})
    _pcmd(session, {"cmd": "press", "keys": ["A"], "frames": 8})
    _pcmd(session, {"cmd": "step", "frames": 30})
    return {"ok": True, "reason": "chosen", "message": f"chose entry {index}",
            "state": _pstate(session)}


def play_save(session):
    reply = _pcmd(session, {"cmd": "save"})
    return {"ok": bool(reply.get("ok")), "reason": "saved" if reply.get("ok") else "refused",
            "message": "saved" if reply.get("ok") else reply.get("error", "the save was refused"),
            "state": _pstate(session)}


# The start menu's option ids, from src/start_menu.c. Which of them a given
# save shows, and in what order, comes from the labels the game draws.
_MENU_OPTIONS = {"pokedex": 0, "pokemon": 1, "party": 1, "bag": 2, "trainer": 3,
                 "save": 4, "options": 5, "exit": 6, "chat": 7, "retire": 8,
                 "routes": 10, "auras": 11}
_MENU_LABELS = {0: "POKeDEX", 1: "POKeMON", 2: "BAG", 4: "SAVE", 5: "OPTIONS",
                6: "EXIT", 10: "ROUTES", 11: "AURAS"}


def play_menu(session, name):
    """Open a start-menu entry by name, where the menu makes that simple.

    The labels the game just drew give the order, and the remembered cursor
    gives the starting point, so a save without a Pokedex still lands on
    the bag. Deeper menus (a bag pocket, a party slot) stay with the caller:
    `choose`, `press` and `shot` cover them without pretending to know them.
    """
    wanted = _MENU_OPTIONS.get(str(name).lower())
    if wanted is None:
        return {"ok": False, "reason": "refused",
                "message": f"no menu entry called {name!r}; try {', '.join(sorted(_MENU_OPTIONS))}",
                "state": _pstate(session)}
    with _Recording(session).require() as recording:
        _pcmd(session, {"cmd": "press", "keys": ["X"], "frames": 10})
        _pcmd(session, {"cmd": "step", "frames": 180})
        labels = _texts_of(recording.report())
        state = _pstate(session)
        if state.get("field_ready"):
            return {"ok": False, "reason": "no_menu", "message": "the start menu didn't open here",
                    "state": state}
        order = []
        for label in labels:
            known = next((o for o, text in _MENU_LABELS.items() if label == text), None)
            if known is not None:
                if known not in order:
                    order.append(known)
            elif 3 not in order and label.isupper():
                # The trainer case carries the player's own name.
                order.append(3)
        if wanted not in order:
            _pcmd(session, {"cmd": "press", "keys": ["B"], "frames": 8})
            _pcmd(session, {"cmd": "step", "frames": 90})
            return {"ok": False, "reason": "no_entry",
                    "message": f"this save's menu has no {name} entry (it shows {', '.join(labels)})",
                    "state": _pstate(session)}
        cursor = ((_pcmd(session, {"cmd": "inspect", "what": "ui"}).get("data") or {})
                  .get("menu_cursor", order[0]))
        at = order.index(cursor) if cursor in order else 0
        steps = (order.index(wanted) - at) % len(order)
        for _ in range(steps):
            _pcmd(session, {"cmd": "press", "keys": ["DOWN"], "frames": 6})
            _pcmd(session, {"cmd": "step", "frames": 16})
        _pcmd(session, {"cmd": "press", "keys": ["A"], "frames": 8})
        _pcmd(session, {"cmd": "step", "frames": 240})
        return {"ok": True, "reason": "opened", "message": f"opened {name}", "labels": labels,
                "state": _pstate(session)}


def parse_play_condition(text):
    """The `until` syntax a shell line uses, as the protocol's condition.

    `map=MAP_HEADER_JUBILIFE_CITY`, `VAR_ARC2_PROGRESS>=31`, `player_free`,
    `text="Alice"`, joined with `and` and `or`. Names are checked by the
    game, which answers a typo with the closest valid one.
    """
    text = text.strip()
    for word, kind in ((" or ", "any"), (" and ", "all")):
        if word in text:
            return {kind: [parse_play_condition(part) for part in text.split(word)]}
    if text.startswith("not "):
        return {"not": parse_play_condition(text[4:])}
    match = _re.match(r"^(VAR_\w+|ITEM_\w+)\s*(==|!=|>=|<=|>|<|=)\s*(-?\d+)$", text)
    if match:
        name, op, value = match.groups()
        return {"var" if name.startswith("VAR_") else "item": name,
                "op": "==" if op == "=" else op, "value": int(value)}
    match = _re.match(r"^(FLAG_\w+)(?:\s*=\s*(true|false))?$", text)
    if match:
        return {"flag": match.group(1), "value": match.group(2) != "false"}
    if "=" in text:
        key, _, value = text.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key in ("tile", "area"):
            return {key: [int(n) for n in value.replace(" ", ",").split(",") if n]}
        if key in ("map", "music", "object", "object_gone"):
            return {key: value}
        if key in ("text", "text_contains"):
            return {"text_contains": value}
        if key in ("var", "flag", "item"):
            return parse_play_condition(value if key != "item" else value)
        raise ValueError(f"don't know the condition {key!r}; `do help` lists them")
    return text


def _dialogue(texts):
    """The lines a person would call dialogue, without menu labels and numbers."""
    out = []
    for text in texts:
        flat = " ".join(text.split())
        if len(flat) >= 12 and " " in flat and any(c.islower() for c in flat):
            out.append(flat)
    return out


def format_changes(report, full=False):
    """A change report as plain lines, story first."""
    changes = (report or {}).get("changes") or {}
    lines = []
    for var in changes.get("vars") or []:
        line = f"{var['name']} {var['from']} -> {var['to']}"
        if var.get("trail"):
            line += f"  (through {', '.join(str(n) for n in var['trail'])})"
        if var.get("undone"):
            line += "  (changed and changed back)"
        lines.append(line)
    for flag in changes.get("flags") or []:
        line = f"{flag['name']} {'set' if flag['to'] else 'cleared'}"
        if flag.get("undone"):
            line = f"{flag['name']} toggled {flag.get('toggles', 2)} times and ended as it began"
        lines.append(line)
    for item in changes.get("items") or []:
        lines.append(f"{item['name']} {item['from']} -> {item['to']}")
    if changes.get("money"):
        money = changes["money"]
        lines.append(f"money {money['from']} -> {money['to']}")
    for badge in changes.get("badges") or []:
        lines.append(f"{badge['name']} {'earned' if badge['earned'] else 'lost'}")
    for mon in changes.get("party") or []:
        to = mon.get("to") or mon.get("from") or {}
        name = (to.get("species") or "?").removeprefix("SPECIES_").title()
        if mon["change"] == "joined":
            lines.append(f"{name} joined at level {to.get('level')}")
        elif mon["change"] == "left":
            lines.append(f"{name} left the party")
        else:
            was = mon.get("from") or {}
            bits = []
            if was.get("species") != to.get("species"):
                bits.append(f"evolved from {(was.get('species') or '?').removeprefix('SPECIES_').title()}")
            if was.get("level") != to.get("level"):
                bits.append(f"level {was.get('level')} -> {to.get('level')}")
            if was.get("hp") != to.get("hp"):
                bits.append(f"HP {was.get('hp')} -> {to.get('hp')}/{to.get('max_hp')}")
            if was.get("status") != to.get("status"):
                bits.append(f"status {to.get('status')}")
            if was.get("moves") != to.get("moves"):
                bits.append("moves " + ", ".join(m.removeprefix("MOVE_").title()
                                                 for m in to.get("moves") or [] if m != "MOVE_NONE"))
            if mon.get("from_slot") not in (None, mon.get("slot")):
                bits.append(f"slot {mon['from_slot']} -> {mon['slot']}")
            lines.append(f"{name}: {'; '.join(bits) or 'changed'}")
    for battle in changes.get("battles") or []:
        who = (battle.get("trainer") or f"trainer {battle['trainer_id']}"
               ) if battle.get("trainer_id", -1) > 0 else "wild"
        lines.append(f"battle ({who}) {battle.get('result')} in {battle.get('turns', 0)} turns")
    if changes.get("music"):
        lines.append("music " + " -> ".join(changes["music"]))
    objects = changes.get("objects") or []
    for obj in objects if full else objects[:8]:
        where = obj.get("to") or obj.get("at") or []
        lines.append(f"{obj.get('name') or 'local id ' + str(obj.get('localid'))} "
                     f"{obj['change']}" + (f" to {tuple(where)}" if where else ""))
    if not full and len(objects) > 8:
        lines.append(f"...and {len(objects) - 8} more people moved or changed maps")
    if report.get("truncated"):
        omitted = {k: v for k, v in (report.get("omitted") or {}).items() if v}
        lines.append(f"(the report was cut to fit 16 KB; left out {omitted})")
    return lines


def _do_verb(session, words, shot):
    verb, rest = words[0].lower(), words[1:]
    text = " ".join(rest)
    if verb == "go":
        keep = "keep-going" in rest or "keep_going" in rest
        bold = "bold" in rest
        rest = [w for w in rest if w not in ("keep-going", "keep_going", "bold")]
        if len(rest) == 2 and all(_re.fullmatch(r"-?\d+", w) for w in rest):
            target = (int(rest[0]), int(rest[1]))
        elif len(rest) == 1 and "=" in rest[0]:
            key, _, value = rest[0].partition("=")
            target = {key: int(value) if value.lstrip("-").isdigit() else value}
        elif len(rest) == 3 and rest[0].startswith("map="):
            target = {"map": rest[0][4:], "x": int(rest[1]), "z": int(rest[2])}
        elif len(rest) == 1:
            target = rest[0]
        else:
            raise ValueError("go wants a tile (go 174 796), a LOCALID name, map=..., or warp=2")
        return play_go(session, target, keep_going=keep, avoid=False if bold else None)
    if verb == "talk":
        return play_talk(session, rest[0], keep_going="keep-going" in rest)
    if verb == "read":
        return play_read(session, keys="B" if "B" in rest else "A")
    if verb == "fight":
        if not rest or rest[0] == "win":
            return play_fight(session, win=True)
        if rest[0] == "run":
            return play_fight(session, win=False, run=True)
        moves = []
        for word in rest:
            word = word.removeprefix("move=").removeprefix("moves=")
            moves.extend(int(m) if m.isdigit() else m for m in word.split(",") if m)
        return play_fight(session, moves=moves or [0])
    if verb == "until":
        frames = 600
        match = _re.search(r"\bmax\s+(\d+)\s*$", text)
        if match:
            frames = int(match.group(1))
            text = text[:match.start()].strip()
        return play_until(session, parse_play_condition(text), frames=frames)
    if verb == "choose":
        return play_choose(session, int(rest[0]))
    if verb == "menu":
        return play_menu(session, rest[0])
    if verb == "press":
        keys = rest[0].split("+")
        frames = int(rest[1]) if len(rest) > 1 else 8
        _pcmd(session, {"cmd": "press", "keys": keys, "frames": frames})
        _pcmd(session, {"cmd": "step", "frames": 16})
        return {"ok": True, "reason": "pressed", "message": f"pressed {'+'.join(keys)}",
                "state": _pstate(session)}
    if verb in ("step", "wait"):
        _pcmd(session, {"cmd": "step", "frames": int(rest[0]) if rest else 60})
        return {"ok": True, "reason": "stepped", "message": "frames passed", "state": _pstate(session)}
    if verb == "save":
        return play_save(session)
    if verb == "shot":
        path = shot(rest[0] if rest else "shot")
        return {"ok": True, "reason": "shot", "message": f"screenshot {path}", "path": path,
                "state": _pstate(session)}
    if verb == "where":
        return {"ok": True, "reason": "where", "message": "", "state": _pstate(session)}
    if verb == "exits":
        reply = _pcmd(session, {"cmd": "path", "exits": True})
        lines = [f"  {e['index']}: {e['kind']} at ({e['x']},{e['z']}) to {pretty_map(e['to'])}"
                 for e in reply.get("exits") or []]
        return {"ok": bool(reply.get("ok")), "reason": "exits",
                "message": "\n".join(lines) or "this map has no exits", "state": _pstate(session)}
    if verb == "warp":
        req = {"cmd": "warp", "map": rest[0], "x": int(rest[1]) if len(rest) > 1 else 0,
               "z": int(rest[2]) if len(rest) > 2 else 0,
               "dir": rest[3] if len(rest) > 3 else "DIR_SOUTH"}
        reply = _pcmd(session, req)
        if not reply.get("ok"):
            return {"ok": False, "reason": "refused", "message": reply.get("error", "warp refused"),
                    "state": _pstate(session)}
        _pcmd(session, {"cmd": "step", "frames": 600,
                        "until": {"any": ["player_free", "script_running", "message_waiting"]}})
        return {"ok": True, "reason": "warped", "message": f"warped to {pretty_map(rest[0])}",
                "state": _pstate(session)}
    if verb == "set":
        for word in rest:
            key, _, value = word.partition("=")
            if key.startswith("VAR_"):
                reply = _pcmd(session, {"cmd": "set_var", "name": key, "value": int(value)})
            elif key.startswith("FLAG_"):
                reply = _pcmd(session, {"cmd": "set_flag", "name": key, "value": value != "false"})
            elif key == "item":
                name, _, qty = value.partition(":")
                reply = _pcmd(session, {"cmd": "give_item", "item": name, "qty": int(qty or 1)})
            elif key == "party":
                species, _, level = value.partition(":")
                reply = _pcmd(session, {"cmd": "set_party", "slot": 0, "species": species,
                                        "level": int(level or 10)})
            else:
                raise ValueError("set wants VAR_X=1, FLAG_X=true, item=ITEM_X or party=SPECIES_X:20")
            if not reply.get("ok"):
                return {"ok": False, "reason": "refused", "message": reply.get("error", "refused"),
                        "state": _pstate(session)}
        return {"ok": True, "reason": "set", "message": "setup applied", "state": _pstate(session)}
    if verb == "report":
        return {"ok": True, "reason": "report", "message": "", "state": _pstate(session)}
    raise ValueError(f"no verb called {verb!r}; `do help` lists them")


def play_do(session, text, shot=None):
    """Run a `do` line and return its plain summary plus the details.

    Verbs run in order and the line stops at the first one that stops early,
    because the next verb usually isn't the right answer to a battle or a
    blocked corridor. The summary always says where the player is, what
    changed, what was said, and why it stopped.
    """
    if shot is None:
        def shot(name):
            path = os.path.abspath(name if name.endswith(".bmp") else name + ".bmp")
            _pcmd(session, {"cmd": "screenshot", "path": path})
            return path
    with _Recording(session) as recording:
        results = []
        full = False
        stopped = None
        pieces = [piece.strip() for piece in text.split(";") if piece.strip()]
        for position, piece in enumerate(pieces):
            piece = piece.strip()
            if not piece:
                continue
            words = _shlex.split(piece)
            if words[0].lower() == "report":
                full = True
            try:
                result = _do_verb(session, words, shot)
            except Exception as exc:
                # A shot to a full disk or a game that died is a stopped
                # line, not a leaked recording: the with above unwinds it
                # either way, and the summary still gets to say where.
                try:
                    now = _pstate(session)
                except Exception:
                    now = {}
                result = {"ok": False,
                          "reason": "bad_verb" if isinstance(exc, (ValueError, IndexError)) else "failed",
                          "message": str(exc) or f"bad verb {piece!r}", "state": now}
            result["verb"] = piece
            results.append(result)
            if not result.get("ok"):
                # "go ...; read; fight" is one thought: a script or a battle
                # is what the next verb is there for.
                following = pieces[position + 1].split()[0].lower() if position + 1 < len(pieces) else ""
                if result.get("reason") in ("script", "battle") and following in ("read", "fight"):
                    continue
                stopped = result
                break
        report = recording.report() if not recording.error else {"ok": False, "frames": 0}
        try:
            state = _pstate(session)
        except Exception:
            state = (results[-1].get("state") if results else {}) or {}
        player = state.get("player") or {}
        lines = []
        for result in results:
            if result.get("message"):
                lines.append(f"{result['verb']}: {result['message']}")
        where = (f"{pretty_map(state.get('map'))} ({player.get('x')},{player.get('z')}) "
                 f"facing {(player.get('dir') or '').removeprefix('DIR_').lower()}")
        if state.get("app") == "battle":
            where = f"in a battle (turn {(state.get('battle') or {}).get('turn', 0)})"
        elif state.get("script") is not None:
            where += ", a script is running"
        lines.append(f"Where: {where} · {report.get('frames', 0)} frames")
        changed = format_changes(report, full=full)
        place = (report.get("changes") or {}).get("place") or {}
        if place.get("from", {}).get("map") != place.get("to", {}).get("map"):
            changed.insert(0, f"map {pretty_map(place['from']['map'])} -> {pretty_map(place['to']['map'])}")
        if recording.error or not report.get("ok"):
            # Never "nothing": nothing is a finding, and this line didn't
            # get to look.
            why = recording.error or report.get("error", "the report was refused")
            lines.append(f"Changed: couldn't record this line ({why})")
        else:
            lines.append("Changed: " + ("; ".join(changed) if changed else "nothing"))
        said = _dialogue(_texts_of(report))
        if said:
            lines.append("Said:")
            lines.extend(f"  {line}" for line in (said if full else said[:12]))
            if not full and len(said) > 12:
                lines.append(f"  ...and {len(said) - 12} more lines (`report` shows them)")
        if stopped:
            lines.append(f"Stopped at {stopped['verb']!r}: {stopped.get('message')}")
        return {"ok": stopped is None, "summary": "\n".join(lines), "results": results,
                "changes": report, "state": state}
