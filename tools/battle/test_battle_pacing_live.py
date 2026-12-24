#!/usr/bin/env python3
"""Run real battles in Instant, Fast and Classic pacing and compare the boxes.

Instant is the case that used to lie: two level 50 Snorlax trade Tackle and
then Thunder Wave lands, which at this seed leaves the rules at 204/235
against 192/223 with the enemy paralysed. The healthboxes and the HD cards
have to say the same thing at the next command menu, and the screenshot is
there to look at. Fast and Classic run the same battle so their gauge timing
can be compared frame by frame.

Usage:
  python3 tools/battle/test_battle_pacing_live.py --build-dir build_linux_dev \
      [--mode instant|fast|classic|all] [--hud pixel|hd] [--out DIR]
"""
import argparse, json, os, sys, tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "dazzling"))
from repro_lib import ReproSession  # noqa: E402

SPEC = {"battle_type": "wild", "seed": 7,
        "player": [{"species": "SPECIES_SNORLAX", "level": 50,
                    "moves": ["MOVE_TACKLE", "MOVE_THUNDER_WAVE", "MOVE_SCRATCH", "MOVE_REST"]}],
        "opponent": [{"species": "SPECIES_SNORLAX", "level": 50, "moves": ["MOVE_TACKLE"]}]}
# A level 100 Blissey taking a Seismic Toss: a bar Classic drains one point
# at a time for hundreds of renders, and Fast bounds.
HIGH_HP = {"battle_type": "wild", "seed": 11,
           "player": [{"species": "SPECIES_BLISSEY", "level": 100,
                       "moves": ["MOVE_SEISMIC_TOSS", "MOVE_TACKLE"]}],
           "opponent": [{"species": "SPECIES_BLISSEY", "level": 100, "moves": ["MOVE_TACKLE"]}]}
PARALYSED = 5          # BATTLE_ANIMATION_PARALYZED, what the box draws
PARALYSIS = 1 << 6     # MON_CONDITION_PARALYSIS, what the rules hold
HD_PAR = 4             # SIM_HUDHD_STATUS_PAR


def wait_for_menu(session, limit=3000):
    for _ in range(limit):
        session.cmd({"cmd": "battle_events"})
        state = session.state()
        if state.get("battle", {}).get("waiting"):
            return state
        session.step(10)
    raise RuntimeError("the battle never reached a command menu")


def hud(session):
    return session.inspect("gen5")["data"]["hud"]


def run(build_dir, mode, hud_mode, out, spec=None, decisions=(0, 1), extra=None, label=None):
    env = {"SIM_HEADLESS_INTERACTIVE_FX": "1", "SIM_FX_REMASTER": "0",
           "SIM_FX_BATTLEHUD": "1", "SIM_FX_HUDHD": "1" if hud_mode == "hd" else "0",
           "SIM_WATCHDOG_SEC": "0"}
    if mode == "instant":
        env["SIM_BATTLE_FAST"] = "1"
    elif mode == "fast":
        env["SIM_TEST_BATTLE_FAST_PACING"] = "1"
    env.update(extra or {})
    session = ReproSession(
        build_dir=build_dir,
        save=os.path.join(ROOT, "tools/dazzling/test/fixtures/fixture_field.sav"),
        layout="wide", renderer="gpu", cine=False, resolution_scale=1,
        extra_env=env, out_dir=out)
    name = label or f"{mode}_{hud_mode}"
    try:
        session.start()
        session.boot_to_field()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(spec or SPEC, f)
            path = f.name
        reply = session.cmd({"cmd": "start_battle", "spec_path": path})
        if not reply.get("ok"):
            raise RuntimeError(f"start_battle failed: {reply}")
        wait_for_menu(session)
        session.step(60)
        frames = [session.state().get("frame")]
        for turn, index in enumerate(decisions, 1):
            session.cmd({"cmd": "battle_decide", "battler": 0, "action": "move",
                         "move_index": index})
            session.step(30)
            wait_for_menu(session)
            session.step(120)
            frames.append(session.state().get("frame"))
            if out:
                session.screenshot(f"{name}_after{turn}")
        state = session.state()
        result = {"mode": mode, "hud": hud_mode, "frames": frames,
                  "battle": state.get("battle"), "hud_data": hud(session),
                  "memory": session.memory()}
        return result
    finally:
        session.close()


def check_instant(result, hud_mode):
    problems = []
    battlers = {b["battler"]: b for b in result["battle"]["battlers"]}
    boxes = {b["b"]: b for b in result["hud_data"]["healthboxes"]}
    expected = {0: (204, 235, 0), 1: (192, 223, PARALYSED)}
    for battler, (hp, max_hp, status) in expected.items():
        rules, box = battlers[battler], boxes[battler]
        if (rules["hp"], rules["max_hp"]) != (hp, max_hp):
            problems.append(f"rules battler {battler} is {rules['hp']}/{rules['max_hp']}, "
                            f"not {hp}/{max_hp}; the seed doesn't reproduce the audited battle")
        if (box.get("hp"), box.get("max_hp")) != (rules["hp"], rules["max_hp"]):
            problems.append(f"box {battler} shows {box.get('hp')}/{box.get('max_hp')} "
                            f"while the rules hold {rules['hp']}/{rules['max_hp']}")
        if box.get("status") != status:
            problems.append(f"box {battler} status is {box.get('status')}, not {status}")
        if box.get("hp_temp") or box.get("damage") or box.get("task"):
            problems.append(f"box {battler} kept animation state: {box}")
    if not battlers[1]["status"] & PARALYSIS:
        problems.append("the enemy isn't paralysed in the rules state")
    hd = result["hud_data"].get("hd") or {}
    if hud_mode == "hd":
        if not hd.get("active"):
            problems.append("the HD HUD never became active, so its cards weren't checked")
        else:
            cards = hd.get("cards") or []
            player = [c for c in cards if c["player"]]
            enemy = [c for c in cards if not c["player"]]
            if not player or not enemy:
                problems.append(f"HD cards are missing a side: {cards}")
            else:
                if (player[0]["hp"], player[0]["max_hp"]) != (204, 235):
                    problems.append(f"HD player card shows {player[0]['hp']}/{player[0]['max_hp']}")
                if enemy[0]["status"] != HD_PAR:
                    problems.append(f"HD enemy card status is {enemy[0]['status']}, not PAR")
                if abs(enemy[0]["hp_frac"] - 192 / 223) > 0.01:
                    problems.append(f"HD enemy bar is {enemy[0]['hp_frac']}, not {192/223:.3f}")
    return problems


# Frame-by-frame Fast gauges in the HD HUD. The KO is the case that matters
# most: the last advance reaches zero a frame before the rules HP commits, and
# the card must not fall back to the starting HP in between.
GAUGE_CASES = {
    "ko": ({"battle_type": "wild", "seed": 11,
            "player": [{"species": "SPECIES_MEW", "level": 100, "moves": ["MOVE_SEISMIC_TOSS"]}],
            "opponent": [{"species": "SPECIES_SNORLAX", "level": 15, "moves": ["MOVE_SPLASH"]}]}, 1, "down"),
    "exact_zero": ({"battle_type": "wild", "seed": 11,
                    "player": [{"species": "SPECIES_MEW", "level": 100, "moves": ["MOVE_SEISMIC_TOSS"]}],
                    "opponent": [{"species": "SPECIES_SNORLAX", "level": 20,
                                  "ivs": [30, 0, 0, 0, 0, 0], "moves": ["MOVE_SPLASH"]}]}, 1, "down"),
    "healing": ({"battle_type": "wild", "seed": 11,
                 "player": [{"species": "SPECIES_MEW", "level": 50, "moves": ["MOVE_RECOVER"]}],
                 "opponent": [{"species": "SPECIES_MEW", "level": 100, "moves": ["MOVE_SEISMIC_TOSS"]}]}, 0, "down_up"),
    "drain": ({"battle_type": "wild", "seed": 11,
               "player": [{"species": "SPECIES_SNORLAX", "level": 50, "moves": ["MOVE_GIGA_DRAIN"]}],
               "opponent": [{"species": "SPECIES_MEW", "level": 100, "moves": ["MOVE_SEISMIC_TOSS"]}]}, 0, "down_up"),
}


def capture_gauge(build_dir, out, name):
    spec, battler, shape = GAUGE_CASES[name]
    env = {"SIM_HEADLESS_INTERACTIVE_FX": "1", "SIM_FX_REMASTER": "0", "SIM_FX_BATTLEHUD": "1",
           "SIM_FX_HUDHD": "1", "SIM_WATCHDOG_SEC": "0", "SIM_TEST_BATTLE_FAST_PACING": "1"}
    session = ReproSession(
        build_dir=build_dir,
        save=os.path.join(ROOT, "tools/dazzling/test/fixtures/fixture_field.sav"),
        layout="wide", renderer="gpu", cine=False, resolution_scale=1,
        extra_env=env, out_dir=out)
    trace = []
    try:
        session.start()
        session.boot_to_field()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(spec, f)
            path = f.name
        reply = session.cmd({"cmd": "start_battle", "spec_path": path})
        if not reply.get("ok"):
            raise RuntimeError(f"start_battle failed: {reply}")
        wait_for_menu(session)
        session.step(60)
        session.cmd({"cmd": "battle_decide", "battler": 0, "action": "move", "move_index": 0})
        previous = None
        for step in range(1, 1801):
            session.step(1)
            data = session.inspect("gen5")
            hud_data = data["data"].get("hud")
            if hud_data is None:
                break
            boxes = {b["b"]: b for b in hud_data["healthboxes"]}
            cards = (hud_data.get("hd") or {}).get("cards") or []
            card = next((c for c in cards if c["player"] == (battler == 0)), None)
            box = boxes.get(battler) or {}
            row = {"step": step, "frame": data.get("frame"), "hp": box.get("hp"),
                   "max_hp": box.get("max_hp"), "hp_temp": box.get("hp_temp"),
                   "damage": box.get("damage"), "task": box.get("task"),
                   "state": box.get("state"),
                   "card_hp": card and card["hp"], "card_frac": card and card["hp_frac"]}
            trace.append(row)
            if out and row["card_frac"] != previous and row["card_frac"] is not None:
                session.screenshot(f"gauge_{name}_{step:04d}")
            previous = row["card_frac"]
            if step % 25 == 0 and step > 50:
                state = session.state()
                if state.get("app") == "field" or state.get("battle", {}).get("waiting"):
                    break
        return {"case": name, "battler": battler, "shape": shape, "trace": trace,
                "battle": session.state().get("battle")}
    finally:
        session.close()


def check_gauge(result):
    problems = []
    fracs = [r["card_frac"] for r in result["trace"] if r["card_frac"] is not None]
    if not fracs:
        return [f"{result['case']}: the HD card never appeared"]
    changes = [f for i, f in enumerate(fracs) if i == 0 or f != fracs[i - 1]]
    print(f"gauge {result['case']}: {len(result['trace'])} frames, card "
          f"{changes[0]:.4f} -> min {min(fracs):.4f} -> {fracs[-1]:.4f}, "
          f"last changes {[round(f, 4) for f in changes[-6:]]}")
    if result["shape"] == "down":
        if any(b > a + 1e-9 for a, b in zip(fracs, fracs[1:])):
            bad = [(r["step"], r["card_frac"], r["hp"], r["hp_temp"], r["task"])
                   for r, n in zip(result["trace"], result["trace"][1:])
                   if r["card_frac"] is not None and n["card_frac"] is not None
                   and n["card_frac"] > r["card_frac"] + 1e-9]
            problems.append(f"{result['case']}: the HD bar rose during a knockout at {bad[:4]}")
        if min(fracs) != 0:
            problems.append(f"{result['case']}: the bar never reached zero")
    else:
        low = min(fracs)
        if not (low < fracs[0] and fracs[-1] > low):
            problems.append(f"{result['case']}: expected damage then recovery, got "
                            f"{fracs[0]:.4f} -> {low:.4f} -> {fracs[-1]:.4f}")
        if any(f >= 0.9999 for f in fracs[fracs.index(low):]) and fracs[-1] < 0.9999:
            problems.append(f"{result['case']}: the bar flashed full during recovery")
        # Recovery itself must be monotonic once it starts rising for good.
        tail = fracs[fracs.index(low):]
        if any(b < a - 1e-9 for a, b in zip(tail, tail[1:])):
            problems.append(f"{result['case']}: recovery wasn't monotonic: {tail}")
    return problems


def main():
    sys.stdout.reconfigure(line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-dir", required=True)
    ap.add_argument("--mode", default="instant", choices=["instant", "fast", "classic", "all"])
    ap.add_argument("--hud", default="pixel", choices=["pixel", "hd", "both"])
    ap.add_argument("--out", help="directory for screenshots and the JSON result")
    ap.add_argument("--high-hp", action="store_true",
                    help="also run a level 100 Blissey in each mode")
    ap.add_argument("--gauge-cases", action="store_true",
                    help="capture Fast KO, exact-zero, healing and drain bars frame by frame")
    ap.add_argument("--only-gauge", choices=sorted(GAUGE_CASES),
                    help="capture just this gauge case and nothing else")
    args = ap.parse_args()
    if args.only_gauge:
        result = capture_gauge(args.build_dir, args.out, args.only_gauge)
        problems = check_gauge(result)
        if args.out:
            os.makedirs(args.out, exist_ok=True)
            with open(os.path.join(args.out, f"gauge_{args.only_gauge}.json"), "w", encoding="utf-8") as f:
                json.dump(result, f, indent=1, default=str)
        for problem in problems:
            print(f"FAIL {problem}")
        return 1 if problems else 0
    modes = ["instant", "fast", "classic"] if args.mode == "all" else [args.mode]
    huds = ["pixel", "hd"] if args.hud == "both" else [args.hud]
    problems, results = [], []
    for mode in modes:
        for hud_mode in huds:
            result = run(args.build_dir, mode, hud_mode, args.out)
            results.append(result)
            boxes = result["hud_data"]["healthboxes"]
            print(f"{mode}/{hud_mode}: frames {result['frames']}, rules "
                  f"{[(b['hp'], b['max_hp'], b['status']) for b in result['battle']['battlers']]}, "
                  f"boxes {[(b.get('hp'), b.get('max_hp'), b.get('status')) for b in boxes]}")
            if mode == "instant":
                problems += [f"{hud_mode}: {p}" for p in check_instant(result, hud_mode)]
            else:
                battlers = {b["battler"]: b for b in result["battle"]["battlers"]}
                for box in boxes:
                    rules = battlers.get(box["b"])
                    if rules and (box.get("hp"), box.get("max_hp")) != (rules["hp"], rules["max_hp"]):
                        problems.append(f"{mode}/{hud_mode}: box {box['b']} disagrees with the rules")
    if args.high_hp:
        for mode in modes:
            result = run(args.build_dir, mode, "pixel", args.out, spec=HIGH_HP,
                         decisions=(0,), label=f"{mode}_high_hp")
            result["high_hp"] = True
            results.append(result)
            battlers = {b["battler"]: b for b in result["battle"]["battlers"]}
            print(f"{mode}/high-hp: frames {result['frames']}, rules "
                  f"{[(b['hp'], b['max_hp']) for b in result['battle']['battlers']]}, boxes "
                  f"{[(b.get('hp'), b.get('max_hp'), b.get('task')) for b in result['hud_data']['healthboxes']]}")
            for box in result["hud_data"]["healthboxes"]:
                rules = battlers.get(box["b"])
                if rules and (box.get("hp"), box.get("max_hp")) != (rules["hp"], rules["max_hp"]):
                    problems.append(f"{mode}/high-hp: box {box['b']} disagrees with the rules")
                if box.get("task"):
                    problems.append(f"{mode}/high-hp: box {box['b']} still has a gauge task at the menu")
        high = {r["mode"]: r for r in results if r.get("high_hp")}
        if "fast" in high and "classic" in high:
            fast_turn = high["fast"]["frames"][1] - high["fast"]["frames"][0]
            classic_turn = high["classic"]["frames"][1] - high["classic"]["frames"][0]
            print(f"high-hp turn: classic {classic_turn} frames, fast {fast_turn}")
            if fast_turn >= classic_turn:
                problems.append("Fast didn't shorten a high-HP turn")
            if high["fast"]["battle"]["battlers"] != high["classic"]["battle"]["battlers"]:
                problems.append("Fast changed the high-HP rules outcome")
    # Instant mustn't change what the rules did, only how long the player waited.
    by_mode = {}
    for result in results:
        by_mode.setdefault(result["mode"], result["battle"]["battlers"])
    if len(by_mode) > 1 and len({json.dumps(v, sort_keys=True) for v in by_mode.values()}) != 1:
        problems.append(f"the rules outcome differs by pacing mode: {by_mode}")
    if args.gauge_cases:
        for name in GAUGE_CASES:
            result = capture_gauge(args.build_dir, args.out, name)
            results.append(result)
            problems += check_gauge(result)
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "pacing.json"), "w", encoding="utf-8") as f:
            json.dump(results, f, indent=1, default=str)
    for problem in problems:
        print(f"FAIL {problem}")
    print("battle pacing live: ok" if not problems else f"{len(problems)} failure(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
