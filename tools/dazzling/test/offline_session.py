#!/usr/bin/env python3
"""Lockstep session helpers shared by the save-identity and offline-service tests.

The helpers sit on run.py's GameClient, so they inherit its per-run directory,
config and process cleanup. They add the things those tests repeat: booting a
save through Continue or the direct-save loader at a fixed clock, waiting for
the field to go idle, warping, and driving a field script to completion while
keeping the dialogue it showed.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import run as scenario_runner  # noqa: E402 - sibling module, stdlib-only tree

FIXTURE = os.path.join(HERE, "fixtures", "fixture_field.sav")


class SessionError(RuntimeError):
    pass


class Session:
    def __init__(self, game, work_root, name, rtc="2026-06-01T12:00:00", mac=None,
                 env=None, config=None):
        env_extra = {"SIM_FIXED_RTC": rtc}
        env_extra.update(env or {})
        config_extra = dict(config or {})
        if mac:
            config_extra["MacAddr"] = mac
        self.name = name
        self.client = scenario_runner.GameClient(
            game, work_root, name, env_extra=env_extra, config_extra=config_extra or None)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def close(self):
        self.client.close()

    @property
    def dir(self):
        return self.client.dir

    @property
    def save_path(self):
        return self.client.save_path

    def cmd(self, obj):
        return self.client.cmd(obj)

    def state(self, **extra):
        return self.client.state(extra or None)

    def step(self, frames):
        return self.cmd({"cmd": "step", "frames": int(frames)})

    def press(self, keys, frames=10):
        if isinstance(keys, str):
            keys = [keys]
        return self.cmd({"cmd": "press", "keys": list(keys), "frames": int(frames)})

    def inspect(self, what):
        return self.cmd({"cmd": "inspect", "what": what}).get("data") or {}

    def wait_field(self, budget=7200, chunk=20):
        """Step until the field is up and no field task owns it."""
        waited = 0
        while True:
            st = self.state()
            if st.get("app") == "field" and st.get("field_ready"):
                return st
            if waited >= budget:
                raise SessionError(f"{self.name}: field not ready within {budget} frames: {st}")
            self.step(chunk)
            waited += chunk

    def boot(self, save=FIXTURE, direct=True, budget=14400):
        """Import a save and reach the field.

        Direct boot uses SIM_BOOT_DIRECT_SAVE, which enqueues the same
        game-start loader Continue uses. Without it the session presses A
        through the title screen and the main menu, so Continue itself runs.
        The caller decides which one the process was started for, because the
        environment variable has to be set before the process exists.
        """
        if save:
            self.cmd({"cmd": "import_save", "path": os.path.abspath(save)})
        if direct:
            return self.wait_field(budget=budget)
        waited = 0
        while True:
            st = self.state()
            if st.get("app") == "field" and st.get("player"):
                break
            if waited >= budget:
                raise SessionError(f"{self.name}: Continue did not reach the field: {st}")
            self.step(100)
            self.press("A", 10)
            waited += 110
        return self.wait_field(budget=budget)

    def warp(self, map_name, x, z, direction="DIR_SOUTH", budget=7200):
        self.wait_field()
        reply = self.cmd({"cmd": "warp", "map": map_name, "x": int(x), "z": int(z),
                          "dir": direction, "_expect_error": True})
        if not reply.get("ok"):
            raise SessionError(f"{self.name}: warp to {map_name} refused: {reply}")
        waited = 0
        while True:
            st = self.state()
            if st.get("map") == map_name and st.get("field_ready"):
                return st
            if waited >= budget:
                raise SessionError(f"{self.name}: warp to {map_name} never settled: {st}")
            self.step(20)
            waited += 20

    def objects(self):
        return self.cmd({"cmd": "objects"}).get("objects") or []

    def talk(self, localid=None, obj=None):
        req = {"cmd": "talk", "_expect_error": True}
        if obj is not None:
            req["object"] = int(obj)
        else:
            req["localid"] = localid
        reply = self.cmd(req)
        if not reply.get("ok"):
            raise SessionError(f"{self.name}: talk {localid or obj} refused: {reply}; "
                               f"objects={[(o['localid'], o['name']) for o in self.objects()]}")
        return reply

    def drive_script(self, choices=(), budget=14400, label="script"):
        """Run the active field script to its end and return its dialogue.

        A message box takes A. A script that stops moving without a message
        box is waiting on a choice or a touch, so the next entry in `choices`
        is applied there: an integer moves down that many rows before A, and
        a string names the key to press. Choices run out to plain A.
        """
        transcript = []
        choices = list(choices)
        waited = 0
        stuck = 0
        last_offset = None
        # A talk or a coordinate event needs a few frames to start its script.
        for _ in range(30):
            st = self.state()
            if st.get("script") or st.get("message_waiting") or st.get("signpost_active"):
                break
            self.step(4)
        while True:
            st = self.state()
            if st.get("app") != "field":
                raise SessionError(f"{self.name}: {label} left the field: {st}; "
                                   f"transcript={transcript}")
            if not st.get("script") and not st.get("message_waiting") \
                    and not st.get("signpost_active"):
                return transcript
            if waited >= budget:
                raise SessionError(f"{self.name}: {label} did not finish within {budget} "
                                   f"frames: {st}; transcript={transcript}")
            if st.get("message_waiting") or st.get("signpost_active"):
                text = (self.inspect("text").get("text") or "").strip()
                if text and (not transcript or transcript[-1] != text):
                    transcript.append(text)
                self.press("A", 6)
                self.step(8)
                waited += 14
                stuck = 0
                last_offset = None
                continue
            offset = (st.get("script") or {}).get("offset")
            stuck = stuck + 1 if offset == last_offset else 0
            last_offset = offset
            if stuck >= 12:
                # About 120 frames at one program counter: an input wait.
                choice = choices.pop(0) if choices else 0
                if isinstance(choice, str):
                    self.press(choice, 10)
                else:
                    for _ in range(int(choice)):
                        self.press("DOWN", 10)
                        self.step(10)
                    self.press("A", 10)
                self.step(20)
                waited += 40
                stuck = 0
                last_offset = None
                continue
            self.step(10)
            waited += 10

    def walk_away(self, budget=3):
        """Prove the player has control again by moving to another tile."""
        start = self.state()
        player = start.get("player") or {}
        origin = (player.get("x"), player.get("z"))
        for key in ("DOWN", "UP", "LEFT", "RIGHT"):
            for _ in range(budget):
                self.press(key, 48)
                self.step(8)
                st = self.state()
                if st.get("script") or st.get("message_waiting"):
                    return st  # a coordinate event fired, so input is live
                now = st.get("player") or {}
                if (now.get("x"), now.get("z")) != origin or st.get("map") != start.get("map"):
                    return st
        raise SessionError(f"{self.name}: player could not move from {origin} on "
                           f"{start.get('map')}: {self.state()}")

    def interact_bg(self, map_name, x, z, direction):
        """Stand on a tile facing a background event and press A at it."""
        self.warp(map_name, x, z, direction)
        self.press("A", 10)
        self.step(30)
        st = self.state()
        if not st.get("script") and not st.get("message_waiting"):
            raise SessionError(f"{self.name}: background event at {map_name} ({x},{z}) "
                               f"facing {direction} did not start: {st}")
        return st

    def choose_menu(self, needle, downs=0, budget=7200, on_page=None):
        """Advance dialogue to a named menu prompt, then pick a row.

        The prompt reaches the text buffer well before the menu accepts
        input, so a fixed settle isn't enough: Down presses sent then are
        dropped, and the caller confirms the first row while believing it
        picked another. The script program counter is the real signal. It
        sits on the Message command while the prompt prints, then moves to
        ShowMenu and stops there, so this waits for it to move and settle.
        """
        transcript = []
        waited = 0
        while True:
            st = self.state()
            text = (self.inspect("text").get("text") or "").strip()
            if text and (not transcript or transcript[-1] != text):
                transcript.append(text)
            if on_page and st.get("message_waiting"):
                on_page()
            if needle in text and st.get("script"):
                prompt_offset = st["script"].get("offset")
                break
            if not st.get("script") or waited >= budget:
                raise SessionError(f"{self.name}: menu {needle!r} never appeared: {st}; "
                                   f"transcript={transcript}")
            if self.state().get("message_waiting"):
                self.press("A", 6)
            self.step(30)
            waited += 36
        stable = 0
        last = prompt_offset
        for _ in range(200):
            self.step(30)
            st = self.state()
            offset = (st.get("script") or {}).get("offset")
            if offset is None:
                raise SessionError(f"{self.name}: script ended before menu {needle!r}")
            if offset == prompt_offset and st.get("message_waiting"):
                if on_page:
                    on_page()
                now = self.state()
                if (now.get("script") or {}).get("offset") == prompt_offset \
                        and now.get("message_waiting"):
                    self.press("A", 6)  # the prompt itself may have page waits
            stable = stable + 1 if offset == last and offset != prompt_offset else 0
            last = offset
            if stable >= 3:
                break
        else:
            raise SessionError(f"{self.name}: menu {needle!r} never became interactive")
        for _ in range(int(downs)):
            self.press("DOWN", 10)
            self.step(30)
        return transcript

    def screenshot(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        return self.cmd({"cmd": "screenshot", "path": os.path.abspath(path)})

    def save_game(self):
        self.wait_field()
        reply = self.cmd({"cmd": "save", "_expect_error": True})
        if not reply.get("ok"):
            raise SessionError(f"{self.name}: save refused: {reply}")
        return self.save_path


def open_session(game, work_root, name, direct=True, **kwargs):
    env = dict(kwargs.pop("env", None) or {})
    if direct:
        env["SIM_BOOT_DIRECT_SAVE"] = "1"
    return Session(game, work_root, name, env=env, **kwargs)
