#!/usr/bin/env python3
"""Random-input soak inside Gen 5 battles.

Boots the fixture save (as the Gen 5 suite does), then loops: start a random spec battle
(wild / trainer / double, random species, levels, moves, held items, bag balls and potions, and
random battle Options: text speed, battle scene, battle style), mash random buttons and
touches (command menu, Fight / Bag / Pokemon / Run, the party and bag screens, yes/no prompts)
until the battle returns to the field, and start the next one.

Recorded (one JSON line each in <out>/events.jsonl, evidence next to it):
  crash       the game exited (assert, signal, sanitizer report: stderr kept)
  hang        no protocol reply within the wall-clock limit (a `sample` of the process kept)
  softlock    no battle event and no change of screen or state for --softlock-frames game
              frames while inputs were sent (screenshot + state + inspect gen5 kept)
  stuck_screen the frame stayed (almost) uniformly white or black for --stuck-frames frames
  long_battle the battle ran past --battle-frames: the driver stops mashing and decides
              (run / first move) to finish it; if that does not end it either -> softlock
A crash, hang or softlock restarts the game process; the soak continues until --minutes.

  python3 tools/dazzling/test/battle_soak.py --game build_macos_release/main --minutes 60 --seed 1 \\
      --out /tmp/dz/soak1 [--hud hd] [--scale 2]
"""
import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run as R  # noqa: E402
from gen5 import driver as D  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))


def _names(fname, lo, hi):
    with open(os.path.join(REPO, "generated", fname)) as f:
        names = [l.strip() for l in f if l.strip()]
    return names[lo:hi]


SPECIES = _names("species.txt", 1, 494)
MOVES = [m for m in _names("moves.txt", 1, None) if m.startswith("MOVE_")]
BALLS = ["ITEM_POKE_BALL", "ITEM_GREAT_BALL", "ITEM_ULTRA_BALL", "ITEM_DUSK_BALL", "ITEM_QUICK_BALL",
         "ITEM_NET_BALL", "ITEM_TIMER_BALL", "ITEM_MASTER_BALL"]
BAG = ["ITEM_POTION", "ITEM_FULL_RESTORE", "ITEM_X_ATTACK", "ITEM_X_SPEED", "ITEM_REVIVE", "ITEM_ANTIDOTE",
       "ITEM_ETHER", "ITEM_POKE_DOLL"]
HELD = ["ITEM_NONE", "ITEM_NONE", "ITEM_NONE", "ITEM_LEFTOVERS", "ITEM_FOCUS_SASH", "ITEM_CHOICE_BAND",
        "ITEM_SITRUS_BERRY", "ITEM_LUM_BERRY", "ITEM_LIFE_ORB", "ITEM_SHED_SHELL", "ITEM_KINGS_ROCK"]
KEYS = ["A"] * 6 + ["B"] * 3 + ["UP", "DOWN", "LEFT", "RIGHT"] * 2 + ["X", "Y", "L", "R", "START", "SELECT"]


def rand_mon(rng, lo, hi):
    m = {"species": rng.choice(SPECIES), "level": rng.randint(lo, hi),
         "moves": rng.sample(MOVES, rng.randint(1, 4))}
    held = rng.choice(HELD)
    if held != "ITEM_NONE":
        m["held_item"] = held
    return m


def rand_spec(rng):
    r = rng.random()
    kind = "wild" if r < 0.55 else ("trainer" if r < 0.85 else "double")
    spec = {"seed": rng.randint(1, 1 << 30)}
    if kind == "wild":
        spec["battle_type"] = "wild"
        spec["opponent"] = [rand_mon(rng, 2, 60)]
    else:
        spec["battle_type"] = "trainer"
        spec["trainer_id"] = rng.choice([1, 1, 2, 3, 5, 8])
        spec["opponent"] = [rand_mon(rng, 2, 60) for _ in range(rng.randint(2 if kind == "double" else 1, 3))]
        if kind == "double":
            spec["double"] = True
    spec["player"] = [rand_mon(rng, 5, 70) for _ in range(rng.randint(2 if kind == "double" else 1, 4))]
    spec["bag"] = [{"item": rng.choice(BALLS), "qty": rng.randint(1, 5)} for _ in range(2)] + \
                  [{"item": rng.choice(BAG), "qty": rng.randint(1, 3)} for _ in range(2)]
    spec["text_speed"] = rng.choice(["slow", "mid", "fast", "fast"])
    spec["battle_scene"] = rng.choice(["on", "on", "off"])
    spec["battle_style"] = rng.choice(["shift", "set"])
    if rng.random() < 0.15:
        spec["field_weather"] = rng.choice([2, 4, 6, 8, 10])
    return kind, spec


def screen_stats(path):
    """(white fraction, black fraction, coarse hash) of a BMP screenshot, sampled sparsely."""
    with open(path, "rb") as f:
        data = f.read()
    off = int.from_bytes(data[10:14], "little")
    w = int.from_bytes(data[18:22], "little", signed=True)
    h = abs(int.from_bytes(data[22:26], "little", signed=True))
    bpb = int.from_bytes(data[28:30], "little") // 8
    stride = (w * bpb + 3) & ~3
    white = black = n = 0
    hsh = 1469598103934665603
    for y in range(0, h, max(1, h // 48)):
        row = off + y * stride
        for x in range(0, w, max(1, w // 64)):
            p = row + x * bpb
            b, g, r = data[p], data[p + 1], data[p + 2]
            n += 1
            if r > 235 and g > 235 and b > 235:
                white += 1
            elif r < 20 and g < 20 and b < 20:
                black += 1
            hsh = ((hsh ^ (r >> 4) ^ (g >> 4 << 4) ^ (b >> 4 << 8)) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return white / max(1, n), black / max(1, n), hsh


class Soak:
    def __init__(self, args):
        self.args = args
        self.rng = random.Random(args.seed)
        self.out = os.path.abspath(args.out)
        os.makedirs(self.out, exist_ok=True)
        self.log = open(os.path.join(self.out, "events.jsonl"), "a")
        self.settings = D.Settings("soak", hud_hd=(args.hud == "hd"), scale=args.scale)
        self.session = None
        self.stats = {"battles": 0, "ended": 0, "frames": 0, "crash": 0, "hang": 0, "softlock": 0,
                      "stuck_screen": 0, "long_battle": 0, "endless": 0, "boots": 0, "presses": 0, "touches": 0,
                      "kinds": {}}
        self.t0 = time.time()

    def record(self, kind, **kw):
        kw.update({"kind": kind, "seed": self.args.seed, "t": round(time.time() - self.t0, 1)})
        self.log.write(json.dumps(kw) + "\n")
        self.log.flush()
        if kind in self.stats:
            self.stats[kind] += 1
        print(f"[soak {self.args.seed}] {kind}: {json.dumps({k: v for k, v in kw.items() if k not in ('spec', 'state', 'gen5', 'stderr')})[:300]}",
              flush=True)

    def evidence_dir(self, tag):
        d = os.path.join(self.out, f"{tag}_{self.stats['battles']:04d}")
        os.makedirs(d, exist_ok=True)
        return d

    def boot(self):
        if self.session is not None:
            self.session.close()
        self.session = D.Session(self.args.game, os.path.join(self.out, "run"), self.settings, f"soak{self.args.seed}")
        self.session.boot()
        self.stats["boots"] += 1

    def keep_process_evidence(self, d, client, sample=False):
        if client is None:
            return ""
        if sample and client.proc.poll() is None:
            subprocess.run(["sample", str(client.proc.pid), "2", "-file", os.path.join(d, "sample.txt")],
                           capture_output=True, timeout=60)
        try:
            shutil.copy(client.stderr_path, os.path.join(d, "game.stderr.log"))
        except OSError:
            pass
        return client.stderr_tail(40)

    def save_inputs(self, d):
        try:
            with open(os.path.join(self.out, "spec_current.json")) as f:
                spec = json.load(f)
        except (OSError, ValueError):
            spec = None
        with open(os.path.join(d, "replay.json"), "w") as f:
            json.dump({"hud": self.args.hud, "scale": self.args.scale, "spec": spec,
                       "inputs": getattr(self, "inputs", []), "events": getattr(self, "n_events", None)}, f)

    def snapshot(self, d, sess):
        self.save_inputs(d)
        info = {}
        try:
            info["state"] = sess.state()
            info["gen5"] = sess.inspect("gen5")
            sess.screenshot(os.path.join(d, "screen.bmp"))
            with open(os.path.join(d, "snapshot.json"), "w") as f:
                json.dump(info, f, indent=1)
        except D.SessionDead:
            pass
        return info

    def battle(self):
        a, rng, sess = self.args, self.rng, self.session
        self.inputs = []

        def act(obj):
            # every frame-advancing command and decision, for --replay (the game is
            # frame-deterministic in lockstep: the same spec + inputs replay the same battle)
            self.inputs.append(obj)
            return sess.cmd(obj)
        kind, spec = rand_spec(rng)
        self.stats["battles"] += 1
        self.stats["kinds"][kind] = self.stats["kinds"].get(kind, 0) + 1
        spec_path = os.path.join(self.out, "spec_current.json")
        with open(spec_path, "w") as f:
            json.dump(spec, f, indent=1)
        if not sess.wait_field():
            raise D.SessionDead("not back in the field before the battle")
        sess.cmd({"cmd": "battle_events"})
        act({"cmd": "start_battle", "spec_path": spec_path})
        frame = 0
        last_progress = 0
        last_sig = None
        in_battle = False
        uniform_since = None
        uniform_kind = None
        next_shot = 0
        forced = False
        decided_turn = None
        forced_turns = 0
        decided_at = 0
        last_turn_change = 0
        last_turn = None
        last_hash = None
        n_events = 0
        bt_waiting = False
        while True:
            # one random input (or a plain step) per iteration
            r = rng.random()
            if forced and bt_waiting and r < 0.15:
                act({"cmd": "press", "keys": ["A"], "frames": 4})
                frame += 4
            elif forced and (r < 0.6 or bt_waiting):
                # finishing: decisions at the command menu; elsewhere (a forced-switch party
                # screen, a yes/no prompt) keep pressing, mostly A and the cursor keys
                act({"cmd": "step", "frames": 8})
                frame += 8
            elif forced:
                key = rng.choice(["A", "A", "UP", "DOWN", "LEFT", "RIGHT", "B"])
                act({"cmd": "press", "keys": [key], "frames": 6})
                frame += 6
            elif r < 0.50:
                key = rng.choice(KEYS)
                n = rng.choice([2, 6, 10, 10, 20])
                act({"cmd": "press", "keys": [key], "frames": n})
                frame += n
                self.stats["presses"] += 1
            elif r < 0.68:
                # bottom screen touch: the battle menus are touch-first (Fight / Bag / Pokemon / Run,
                # move buttons, party and bag pages)
                x, y = rng.randint(0, 255), rng.randint(0, 191)
                if rng.random() < 0.5:  # bias to the four command buttons
                    x, y = rng.choice([(128, 90), (40, 170), (128, 175), (216, 170)])
                act({"cmd": "touch", "x": x, "y": y, "frames": rng.choice([2, 6, 10])})
                frame += 6
                self.stats["touches"] += 1
            else:
                n = rng.choice([4, 10, 30, 60])
                act({"cmd": "step", "frames": n})
                frame += n
            st = sess.state()
            evs = sess.cmd({"cmd": "battle_events"}).get("events") or []
            if evs:
                n_events += len(evs)
                self.n_events = n_events
                last_progress = frame
            app = st.get("app")
            if app == "battle":
                in_battle = True
            elif in_battle and app == "field":
                self.stats["ended"] += 1
                self.stats["frames"] += frame
                res = next((e.get("result") for e in evs if e.get("type") == "battle_end"), None)
                return {"kind": kind, "frames": frame, "events": n_events, "result": res}
            if not in_battle:
                if frame > 2400:
                    d = self.evidence_dir("nostart")
                    info = self.snapshot(d, sess)
                    self.record("softlock", where="battle_start", frames=frame, spec=spec, dir=d,
                                app=app, state=info.get("state"))
                    raise D.SessionDead("battle never started")
                continue
            bt = st.get("battle") or {}
            bt_waiting = bool(bt.get("waiting"))
            if forced and bt.get("waiting") and (bt.get("turn") != decided_turn or frame - decided_at > 400):
                # (again every 400 frames on the same turn: a decision the menu rejected, e.g. a
                # Choice-locked or PP-less move, or a submenu still open, is not consumed)
                if bt.get("turn") == decided_turn:
                    for _ in range(3):
                        act({"cmd": "press", "keys": ["B"], "frames": 6})
                        act({"cmd": "step", "frames": 14})
                        frame += 20
                decided_turn, decided_at = bt.get("turn"), frame
                k = forced_turns
                forced_turns += 1

                def n_moves(battler):
                    # the battler's spec moveset size (a decision for an empty slot is not taken)
                    sid = next((b.get("species") for b in bt.get("battlers") or [] if b.get("battler") == battler), None)
                    mon = next((m for m in spec["player"] if m["species"] == sid), None)
                    return max(1, len(mon["moves"])) if mon else 1
                action = "run" if kind == "wild" and k % 2 == 0 else "move"
                act({"cmd": "battle_decide", "battler": 0, "action": action, "move_index": k % n_moves(0)})
                if spec.get("double"):
                    act({"cmd": "battle_decide", "battler": 2, "action": "move", "move_index": k % n_moves(2), "target": 1})
            sig = (bt.get("turn"), bt.get("waiting"), tuple((b.get("battler"), b.get("hp"), b.get("species_id"))
                                                           for b in bt.get("battlers") or []))
            if sig != last_sig:
                last_sig = sig
                last_progress = frame
            if bt.get("turn") != last_turn:
                last_turn, last_turn_change = bt.get("turn"), frame
            if frame >= next_shot:
                next_shot = frame + a.shot_every
                shot = os.path.join(self.out, "run", f"cur{a.seed}.bmp")
                sess.screenshot(shot)
                wf, bf, hsh = screen_stats(shot)
                if hsh != last_hash:
                    last_hash = hsh
                    last_progress = frame
                uk = "white" if wf >= 0.97 else ("black" if bf >= 0.97 else None)
                if uk is None:
                    uniform_since, uniform_kind = None, None
                elif uk != uniform_kind:
                    uniform_since, uniform_kind = frame, uk
                elif frame - uniform_since >= a.stuck_frames:
                    d = self.evidence_dir(f"stuck_{uk}")
                    info = self.snapshot(d, sess)
                    self.record("stuck_screen", color=uk, frames=frame, since=uniform_since, spec=spec, dir=d,
                                state=info.get("state"))
                    raise D.SessionDead(f"screen stuck {uk}")
            if frame - last_progress >= a.softlock_frames:
                d = self.evidence_dir("softlock")
                info = self.snapshot(d, sess)
                self.record("softlock", where="battle", frames=frame, idle=frame - last_progress, spec=spec, dir=d,
                            forced=forced, state=info.get("state"))
                raise D.SessionDead("softlock")
            if not forced and frame > a.battle_frames:
                forced = True
                last_progress = frame
                self.record("long_battle", frames=frame, kind_=kind, events=n_events)
                # leave any open submenu: B a few times before deciding
                for _ in range(6):
                    act({"cmd": "press", "keys": ["B"], "frames": 6})
                    act({"cmd": "step", "frames": 20})
                    frame += 26
            if forced and frame > a.battle_frames * 2:
                if frame - last_turn_change < a.softlock_frames:
                    # turns still advance: an endless battle (moves that cannot KO, no run), not a lock
                    self.record("endless", frames=frame, turn=last_turn, spec=spec)
                    raise D.SessionDead("endless battle abandoned")
                d = self.evidence_dir("endless")
                info = self.snapshot(d, sess)
                self.record("softlock", where="forced_end", frames=frame, spec=spec, dir=d, state=info.get("state"))
                raise D.SessionDead("battle did not end after forcing")

    def run(self):
        deadline = self.t0 + self.args.minutes * 60
        while time.time() < deadline:
            try:
                if self.session is None or not self.session.alive():
                    try:
                        self.boot()
                    except (R.GameError, D.SessionDead) as e:
                        raise D.SessionDead(f"boot: {e}")
                res = self.battle()
                self.log.write(json.dumps(dict(res, kind_="battle", seed=self.args.seed)) + "\n")
                self.log.flush()
                if self.stats["battles"] % 10 == 0:
                    print(f"[soak {self.args.seed}] {self.stats['battles']} battles, {self.stats['ended']} ended, "
                          f"{(time.time() - self.t0) / 60:.1f} min", flush=True)
                del res
            except D.SessionDead as e:
                client = self.session.client if self.session else None
                msg = str(e)
                if client is not None and (client.proc.poll() is not None or "exited" in msg or "closed" in msg):
                    d = self.evidence_dir("crash")
                    self.save_inputs(d)
                    tail = self.keep_process_evidence(d, client)
                    shutil.copy(os.path.join(self.out, "spec_current.json"), d) if os.path.exists(
                        os.path.join(self.out, "spec_current.json")) else None
                    self.record("crash", detail=msg[:300], exit=client.proc.returncode, dir=d, stderr=tail[-3000:])
                elif client is not None and "timeout" in msg:
                    d = self.evidence_dir("hang")
                    self.save_inputs(d)
                    tail = self.keep_process_evidence(d, client, sample=True)
                    if os.path.exists(os.path.join(self.out, "spec_current.json")):
                        shutil.copy(os.path.join(self.out, "spec_current.json"), d)
                    self.record("hang", detail=msg[:300], dir=d, stderr=tail[-2000:])
                if self.session:
                    self.session.close()
                self.session = None
        if self.session:
            self.session.close()
        shutil.rmtree(os.path.join(self.out, "run"), ignore_errors=True)
        self.stats["minutes"] = round((time.time() - self.t0) / 60, 1)
        self.stats["seed"] = self.args.seed
        with open(os.path.join(self.out, "summary.json"), "w") as f:
            json.dump(self.stats, f, indent=1)
        print(f"[soak {self.args.seed}] done: {json.dumps(self.stats)}", flush=True)
        bad = self.stats["crash"] + self.stats["hang"] + self.stats["softlock"] + self.stats["stuck_screen"]
        return 1 if bad else 0


def replay(args):
    """Replay one recorded battle (<evidence dir>/replay.json) in a fresh game: the same spec and
    the same frame-advancing inputs and decisions; prints the final state, saves replay_end.bmp."""
    with open(os.path.join(args.replay, "replay.json")) as f:
        rec = json.load(f)
    out = os.path.join(args.replay, "replay_run")
    st = D.Settings("replay", hud_hd=(rec.get("hud") == "hd"), scale=rec.get("scale", 2))
    sess = D.Session(args.game, out, st, "replay")
    sess.boot()
    if not sess.wait_field():
        print("replay: field not ready")
        return 2
    spec_path = os.path.join(out, "spec.json")
    with open(spec_path, "w") as f:
        json.dump(rec["spec"], f)
    sess.cmd({"cmd": "battle_events"})
    n = 0
    try:
        events = 0
        ended_at = None
        seen_battle = False
        for obj in rec["inputs"]:
            if obj.get("cmd") == "start_battle":
                obj = dict(obj, spec_path=spec_path)
            sess.cmd(obj)
            n += 1
            events += len(sess.cmd({"cmd": "battle_events"}).get("events") or [])
            app = sess.state().get("app")
            seen_battle = seen_battle or app == "battle"
            if ended_at is None and seen_battle and app == "field":
                ended_at = n
            if args.stop_at and n >= args.stop_at:
                break
        print(f"replay: {n} inputs, {events} battle events, back in the field after input {ended_at}"
              f" (recorded: {len(rec['inputs'])} inputs, {rec.get('events')} events)")
        st_ = sess.state()
        print(json.dumps(st_.get("battle") or {"app": st_.get("app")})[:800])
        sess.screenshot(os.path.join(args.replay, "replay_end.bmp"))
        if args.keep_open:
            input("replay: game left open, press Enter to quit ")
        return 0
    except D.SessionDead as e:
        print(f"replay: game died after {n} inputs: {e}\n{sess.stderr_tail(30)}")
        return 1
    finally:
        sess.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default=os.path.join(REPO, "build_macos_release", "main"))
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="/tmp/dz/battle-soak")
    ap.add_argument("--hud", choices=("pixel", "hd"), default="pixel")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--battle-frames", type=int, default=30000, help="mash this long, then decide to finish")
    ap.add_argument("--softlock-frames", type=int, default=5400)
    ap.add_argument("--stuck-frames", type=int, default=900)
    ap.add_argument("--shot-every", type=int, default=150)
    ap.add_argument("--replay", help="replay a recorded battle from an evidence dir (replay.json)")
    ap.add_argument("--stop-at", type=int, default=0, help="--replay: stop after N inputs")
    ap.add_argument("--keep-open", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if args.replay:
        return replay(args)
    return Soak(args).run()


if __name__ == "__main__":
    sys.exit(main())
