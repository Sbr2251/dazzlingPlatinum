"""Game sessions and the battle driver for the Gen 5 battle suite.

A Session is one headless game process (run.py's GameClient) booted into the field from
fixtures/fixture_field.sav. Session.battle() runs one spec battle (start_battle) in lockstep:
it steps a few frames at a time, polls state / battle_events / inspect gen5, feeds decisions
from a plan callback, hands every sample to the checkers, and returns a BattleRun.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_DIR = os.path.dirname(HERE)
REPO = os.path.abspath(os.path.join(TEST_DIR, "..", "..", ".."))
sys.path.insert(0, TEST_DIR)
import run as R  # noqa: E402

FIXTURE_SAVE = os.path.join(TEST_DIR, "fixtures", "fixture_field.sav")


class Settings:
    """One rendering configuration (the owner plays at scale 4 with interactive FX)."""

    def __init__(self, name, hud_hd=False, scale=4, interactive_fx=True, spec_extra=None, prj=None,
                 env_extra=None, tag=""):
        self.name = name
        self.hud_hd = hud_hd
        self.scale = scale
        self.interactive_fx = interactive_fx
        # Settings-matrix cell: per-battle Options merged into every spec (text_speed,
        # battle_scene, battle_style), sim_config_prj.ini keys (60Fps=false) and extra env
        # (SIM_DEBUG_FF_HOLD=1). `tag` names the cell in the label.
        self.spec_extra = dict(spec_extra or {})
        self.prj = dict(prj or {})
        self.env_extra = dict(env_extra or {})
        self.tag = tag

    def env(self):
        env = {
            "SIM_RENDERER": "gpu",
            "SIM_FX_BATTLEHUD": "1",
            "SIM_GEN5_ASSETS_DIR": os.path.expanduser("~/dz-team/gen5-assets"),
        }
        if self.interactive_fx:
            env["SIM_HEADLESS_INTERACTIVE_FX"] = "1"
        if self.hud_hd:
            env["SIM_FX_HUDHD"] = "1"
        env.update(self.env_extra)
        return env

    def config(self):
        return {"ScreenLayout": "wide", "InternalResolutionScale": str(self.scale)}

    def label(self):
        return f"{'hd' if self.hud_hd else 'pixel'}-x{self.scale}" + (f"-{self.tag}" if self.tag else "")


class SessionDead(Exception):
    pass


class Session:
    def __init__(self, game, work_root, settings, name):
        self.game = game
        self.work_root = work_root
        self.settings = settings
        self.name = name
        self.client = None
        self.boots = 0
        self.settle_needed = False

    # ---- process lifetime
    def boot(self):
        self.close()
        os.makedirs(self.work_root, exist_ok=True)
        self.client = R.GameClient(self.game, self.work_root, self.name,
                                   env_extra=self.settings.env(), config_extra=self.settings.config(),
                                   prj_extra=self.settings.prj or None)
        c = self.client
        c.cmd({"cmd": "import_save", "path": FIXTURE_SAVE})
        # Same title/continue sequence as smoke_self_contained_battle.json
        c.cmd({"cmd": "step", "frames": 900})
        for _ in range(8):
            c.cmd({"cmd": "press", "keys": ["A"], "frames": 10})
            c.cmd({"cmd": "step", "frames": 290})
        c.cmd({"cmd": "step", "frames": 600})
        st = c.state()
        if st.get("app") != "field":
            raise SessionDead(f"boot did not reach the field (app={st.get('app')})")
        self.boots += 1

    def ensure(self):
        if self.client is None or self.client.proc.poll() is not None:
            self.boot()

    def close(self):
        if self.client is not None:
            try:
                self.client.close()
            except Exception:
                pass
            self.client = None

    def alive(self):
        return self.client is not None and self.client.proc.poll() is None

    def stderr_tail(self, n=25):
        return self.client.stderr_tail(n) if self.client else ""

    # ---- protocol helpers
    def cmd(self, obj, timeout=120):
        try:
            return self.client.cmd(obj, timeout=timeout)
        except R.GameError as e:
            raise SessionDead(str(e))

    def state(self):
        try:
            return self.client.state()
        except R.GameError as e:
            raise SessionDead(str(e))

    def inspect(self, what="gen5"):
        r = self.cmd({"cmd": "inspect", "what": what})
        return r.get("data") or {}

    def screenshot(self, path):
        self.cmd({"cmd": "screenshot", "path": path})
        return path

    def wait_field(self, budget=1800):
        waited = 0
        while waited < budget:
            st = self.state()
            if st.get("app") == "field" and not st.get("script"):
                # field_ready: the map runs and no field task (the battle's return to the
                # field) is active; start_battle is refused until then
                if st.get("field_ready") is True:
                    self.settle_needed = False
                    return True
                if st.get("field_ready") is None:  # a build without field_ready: let it settle
                    if self.settle_needed:
                        self.cmd({"cmd": "step", "frames": 240})
                        self.settle_needed = False
                    return True
                self.cmd({"cmd": "step", "frames": 10})
                waited += 10
                continue
            self.cmd({"cmd": "press", "keys": ["B"], "frames": 10})
            self.cmd({"cmd": "step", "frames": 20})
            waited += 30
        return False


class BattleRun:
    """Everything one spec battle produced."""

    def __init__(self):
        self.outcome = None  # ended | softlock | crash | timeout | plan_error
        self.detail = ""
        self.frames = 0
        self.wall = 0.0
        self.events = []
        self.samples = []  # (frame_rel, gen5 data, waiting)
        self.shots = {}  # tag -> bmp path
        self.anims = []  # move animations: dict(move, attacker, defender, start, end, samples)
        self.turns = 0
        self.stderr = ""
        self.result = None  # battle_end result
        self.levels = set()  # (species_id, level) battler 0 had during the battle
        self.final_state = None  # the field state after the battle
        self.menu_samples = []  # (frame, gen5) at each decision: the settled command menu


class Ctx:
    """What a plan callback sees when the action menu waits."""

    def __init__(self, run, turn, state, gen5):
        self.run = run
        self.turn = turn
        self.state = state
        self.gen5 = gen5

    def events_of(self, kind, **kw):
        return [e for e in self.run.events if e.get("type") == kind and all(e.get(k) == v for k, v in kw.items())]

    def anims_of(self, move=None):
        return [a for a in self.run.anims if move is None or a["move"] == move]


SWITCH_MOVES = ("MOVE_U_TURN", "MOVE_BATON_PASS")
with open(os.path.join(REPO, "generated", "moves.txt")) as _f:
    _MOVES = [l.strip() for l in _f if l.strip()]
SWITCH_MOVE_IDS = tuple(_MOVES.index(m) for m in SWITCH_MOVES if m in _MOVES)


def _next_slot(party_size, fainted, cur):
    for i in range(party_size):
        if i != cur and i not in fainted:
            return i
    return None


def default_end(ctx):
    return {"action": "run"}


def battle(session, spec, plan, spec_dir, tag, on_sample=None, max_frames=12000, idle_limit=2400,
           step_frames=4, shot_dir=None, max_turns=12, decide_delay=48):
    """Run one spec battle.

    plan(ctx) -> decision dict for battler 0 (battle_decide fields) or None to run away.
    on_sample(run, frame, gen5, waiting, session) is called for every polled sample; it may
    take screenshots of the current frame through session.screenshot().
    """
    run = BattleRun()
    session.ensure()
    if session.settings.spec_extra:
        spec = dict(spec, **session.settings.spec_extra)
    spec_path = os.path.join(spec_dir, f"{tag}.json")
    with open(spec_path, "w") as f:
        json.dump(spec, f, indent=1)
    t0 = time.time()
    try:
        if not session.wait_field():
            raise SessionDead("not back in the field before the battle")
        session.cmd({"cmd": "battle_events"})  # drain
        session.cmd({"cmd": "start_battle", "spec_path": spec_path})
        frame = 0
        last_progress = 0
        decided_turn = -1
        in_battle_seen = False
        anim_cur = None
        last_sig = None
        waiting_since = None
        press_after, press_every = 90, 60
        party_size = len(spec.get("player") or [])
        doubles = bool(spec.get("double")) or spec.get("battle_type") in ("double", "totem")
        fainted = set()
        cur_slot = 0
        quiet_step = step_frames * 2
        cur_step = step_frames
        while True:
            session.cmd({"cmd": "step", "frames": cur_step})
            frame += cur_step
            st = session.state()
            evs = session.cmd({"cmd": "battle_events"}).get("events") or []
            if evs:
                for e in evs:
                    e["_frame"] = frame
                run.events.extend(evs)
                last_progress = frame
            app = st.get("app")
            if app == "battle":
                in_battle_seen = True
            elif in_battle_seen and app == "field":
                run.outcome = "ended"
                run.final_state = st
                break
            if not in_battle_seen:
                if frame > 1800:
                    run.outcome = "plan_error"
                    run.detail = f"battle never started (app={app})"
                    break
                continue
            gen5 = session.inspect("gen5")
            if not gen5.get("active"):
                continue
            waiting = bool((st.get("battle") or {}).get("waiting"))
            for bt in (st.get("battle") or {}).get("battlers") or []:
                if bt.get("battler") == 0 and bt.get("level"):
                    run.levels.add((bt.get("species_id"), bt["level"]))
            run.samples.append((frame, gen5, waiting))
            # move animation bookkeeping
            anim = gen5.get("anim") or {}
            if anim_cur is not None and anim.get("active") and (anim.get("move"), anim.get("is_move"), anim.get("attacker")) != \
                    (anim_cur["move"], anim_cur["is_move"], anim_cur["attacker"]):
                anim_cur["end"] = frame  # back-to-back animations: close the previous one
                anim_cur = None
            if anim.get("active") and anim_cur is None:
                anim_cur = {"move": anim.get("move"), "is_move": anim.get("is_move"), "arc": anim.get("arc"),
                            "attacker": anim.get("attacker"), "defender": anim.get("defender"),
                            "start": frame, "end": None, "samples": [],
                            "before": [run.samples[-2][:2]] if len(run.samples) >= 2 else []}
                run.anims.append(anim_cur)
                last_progress = frame
            if anim_cur is not None:
                anim_cur["samples"].append((frame, gen5))
                if not anim.get("active"):
                    anim_cur["end"] = frame
                    anim_cur = None
                    last_progress = frame
            if on_sample:
                on_sample(run, frame, gen5, waiting, session)
            # fine steps while something animates; coarser while the battle sits idle
            busy = anim.get("active") or anim_cur is not None or (gen5.get("cam") or {}).get("phase") != "idle"
            cur_step = step_frames if busy or waiting else quiet_step
            # forced switches (faint, U-turn, Baton Pass) are answered with queued switch decisions
            for e in evs:
                kind = e.get("type")
                if kind in ("switch", "send_out") and e.get("battler") == 0 and e.get("party_slot") is not None:
                    cur_slot = e.get("party_slot")
                if kind == "faint" and e.get("battler") == 0:
                    fainted.add(cur_slot)
                    nxt = _next_slot(party_size, fainted, cur_slot)
                    if nxt is not None:
                        session.cmd({"cmd": "battle_decide", "battler": 0, "action": "switch", "party_slot": nxt})
                if kind == "move_used" and e.get("battler") == 0 and e.get("move_id") in SWITCH_MOVE_IDS:
                    nxt = _next_slot(party_size, fainted, cur_slot)
                    if nxt is not None:
                        session.cmd({"cmd": "battle_decide", "battler": 0, "action": "switch", "party_slot": nxt})
            if not waiting:
                waiting_since = None
            if waiting:
                last_progress = frame
                if waiting_since is None:
                    waiting_since = frame
                turn = (st.get("battle") or {}).get("turn", 0)
                # decide only once the menu has been up decide_delay frames: the HUD, the menu and
                # the resting camera are on screen for the layout rules first, as a player sees them
                due = decided_turn != turn or frame - run.__dict__.get("_decided_at", 0) > 1200
                if due and frame - waiting_since >= decide_delay:
                    ctx = Ctx(run, turn, st, gen5)
                    d = plan(ctx) if run.turns < max_turns else None
                    if d is None:
                        d = {"action": "run"}
                    if isinstance(d, dict) and "press" in d:
                        # the plan presses a button at the open command menu (e.g. START toggles the
                        # healthbox HP numbers), then is asked again on a later sample
                        session.cmd({"cmd": "press", "keys": [d["press"]], "frames": d.get("frames", 4)})
                        frame += d.get("frames", 4)
                        session.cmd({"cmd": "step", "frames": 8})
                        frame += 8
                        d = "wait"
                    if d != "wait":  # "wait": the plan wants more frames of this menu first
                        run.menu_samples.append((frame, gen5))
                        req = {"cmd": "battle_decide", "battler": 0}
                        if doubles and d.get("action") == "move":
                            req["target"] = 1  # the target menu only takes a queued target >= 0
                        req.update(d)
                        session.cmd(req)
                        if doubles and d.get("action") != "run":
                            req2 = dict(req)
                            req2["battler"] = 2
                            session.cmd(req2)
                        decided_turn = turn
                        run.__dict__["_decided_at"] = frame
                        run.turns += 1
            # the Gen 5 timeline moving (intro, send-outs, camera eases) is progress too
            cam = gen5.get("cam") or {}
            sig = (cam.get("phase"), cam.get("moving"), cam.get("away"),
                   tuple(bool((b.get("send_out") or {}).get("done")) for b in gen5.get("battlers") or []),
                   ((gen5.get("hud") or {}).get("strip") or {}).get("visible"))
            if sig != last_sig:
                last_sig = sig
                last_progress = frame
            idle = frame - last_progress
            if not waiting and idle >= press_after and idle % press_every < step_frames:
                # text that waits for a button (trainer intro lines, level-up stats, nickname /
                # Pokedex prompts after a catch): A, but B once something was caught
                # after a thrown ball (the last item / turn event is an item), B: it advances the
                # "Gotcha!" text too and answers No to the nickname prompt
                # (the Pokedex page after a catch hides the strip and needs A)
                last = next((e.get("type") for e in reversed(run.events) if e.get("type") in ("item", "turn_start")), None)
                strip_up = ((gen5.get("hud") or {}).get("strip") or {}).get("visible")
                key = "B" if last == "item" and strip_up else "A"
                session.cmd({"cmd": "press", "keys": [key], "frames": 10})
                frame += 10
            if idle > idle_limit:
                run.outcome = "softlock"
                run.detail = f"no battle event, menu or camera change for {idle} frames"
                break
            if frame > max_frames:
                run.outcome = "timeout"
                run.detail = f"battle still running after {frame} frames"
                break
        run.frames = frame
    except SessionDead as e:
        run.outcome = "crash"
        run.detail = str(e)[:400]
        run.stderr = session.stderr_tail(30)
        session.close()
    run.wall = time.time() - t0
    for e in run.events:
        if e.get("type") == "battle_end":
            run.result = e.get("result")
    if run.outcome in ("softlock", "timeout") and shot_dir and session.alive():
        try:
            run.shots["stuck"] = session.screenshot(os.path.join(shot_dir, f"{tag}_stuck.bmp"))
        except SessionDead:
            pass
    session.settle_needed = True
    # A lost spec battle returns to the same spot in the field (no blackout: the spec party is
    # a loaner), so the next battle runs in the same process
    run.lost = len([e for e in run.events if e.get("type") == "faint" and e.get("battler") in (0, 2)]) >= len(spec.get("player") or [1])
    if run.outcome in ("softlock", "timeout", "plan_error"):
        session.close()  # the next battle starts from a fresh process
    return run
