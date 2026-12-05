#!/usr/bin/env python3
"""Gen 5 battle test suite: layout / occlusion, move animations, stat changes and status,
species, and battle flows, on the headless lockstep protocol.

  python3 tools/dazzling/test/gen5_suite.py --tier smoke          # ~minutes
  python3 tools/dazzling/test/gen5_suite.py --tier full -j 6      # every move (foe->player: a stratified third), species, flows
  python3 tools/dazzling/test/gen5_suite.py --tier all -j 6       # every move in both directions
  python3 tools/dazzling/test/gen5_suite.py --tier full --layers moves --filter thunder

Writes an HTML report (summary, findings by rule, failing cases with evidence screenshots and
contact sheets, timings, the foe elevation table and galleries) to --out
(default /tmp/dz/gen5-suite-report). Capture BMPs are deleted; only report PNGs stay.
See tools/dazzling/test/README.md, "Gen 5 battle suite".
"""
import argparse
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from gen5 import cases as K  # noqa: E402
from gen5 import checks as C  # noqa: E402
from gen5 import driver as D  # noqa: E402
from gen5 import report as REP  # noqa: E402

REPO = D.REPO


def default_game():
    for cand in ("build_macos_release/main", "build_macos/main"):
        p = os.path.join(REPO, cand)
        if os.path.exists(p):
            return p
    return os.path.join(REPO, "build_macos_release/main")


class CaseRunner:
    def __init__(self, args, out_dir):
        self.args = args
        self.out = out_dir
        self.shots = os.path.join(out_dir, "work", "shots")
        self.specs = os.path.join(out_dir, "work", "specs")
        self.img = os.path.join(out_dir, "img")
        for d in (self.shots, self.specs, self.img):
            os.makedirs(d, exist_ok=True)

    def run_case(self, case, session):
        t0 = time.time()
        violations = {}
        shot_files = []
        uid = f"{case.id}@{case.settings.label()}"
        case_dir = os.path.join(self.shots, uid)
        os.makedirs(case_dir, exist_ok=True)
        catch = case.id.startswith("flow_catch_")
        oam_every = [0]

        def on_sample(run, frame, g, waiting, sess):
            for v in C.layout_violations(g, frame):
                k = v.key()
                if k in violations:
                    violations[k][1] += 1
                    old = violations[k][0]
                    if v.pct > old.pct * 1.25 and v.pct > old.pct + 0.03:
                        # keep the evidence of the worst sample
                        path = os.path.join(case_dir, f"v{len(shot_files):02d}_{frame:06d}.bmp")
                        sess.screenshot(path)
                        shot_files.append(path)
                        v.shot = path
                        violations[k][0] = v
                    elif v.pct > old.pct:
                        old.pct = v.pct
                    continue
                path = os.path.join(case_dir, f"v{len(violations):02d}_{frame:06d}.bmp")
                sess.screenshot(path)
                shot_files.append(path)
                v.shot = path
                violations[k] = [v, 1]
            if hasattr(case, "on_sample"):
                case.on_sample(run, frame, g, waiting, sess)
            if case.want_shot(run, frame, g, waiting):
                path = os.path.join(case_dir, f"s{frame:06d}.bmp")
                sess.screenshot(path)
                shot_files.append(path)
                case.shot_frames[frame] = (path, g)
            if catch and run.turns >= 1:
                oam_every[0] += 1
                if oam_every[0] % 2 == 0:
                    foe = C.battler(g, False)
                    zone = foe.get("pad") or foe.get("quad") if foe else None
                    if zone:
                        zone = C.grow(zone, 10, 0.1)
                        objs = sess.inspect("gen5oam").get("objs") or []
                        hits = 0
                        for o in objs:
                            x = o[0] - 512 if o[0] >= 400 else o[0]
                            y = o[1] - 256 if o[1] >= 192 else o[1]
                            if o[2] <= 32 and o[3] <= 32 and C.contains(zone, x + o[2] / 2, y + o[3] / 2):
                                hits += 1
                        if hits:
                            case.extra["ball_obj_frames"] = case.extra.get("ball_obj_frames", 0) + 1
                            if "ball_shot" not in case.extra:
                                path = os.path.join(case_dir, f"ball_{frame:06d}.bmp")
                                sess.screenshot(path)
                                shot_files.append(path)
                                case.shot_frames[frame] = (path, g)
                                case.extra["ball_shot"] = frame
                        case.extra.setdefault("throw_frame", frame)

        spec = case.spec()
        pre_findings = []
        if case.run_pre:
            try:
                case.run_pre(session, self.specs, case_dir)
            except D.SessionDead as e:
                pre_findings.append(K.Finding("crash", "fail", f"game crashed in the battles before the case's own: {e}"))
                session.close()
        for attempt in range(2):
            run = D.battle(session, spec, case.plan, self.specs, uid, on_sample=on_sample,
                           max_frames=case.max_frames, idle_limit=case.idle_limit, shot_dir=case_dir,
                           max_turns=case.max_turns)
            started = any(e.get("type") == "battle_start" for e in run.events)
            if run.outcome != "crash" or started or attempt or case.run_pre:
                break
            # A crash before battle_start (it used to be start_battle on a field that was not
            # ready, FieldBattleDTO_Init -> GetTileAttributes; the game now refuses that and the
            # driver waits for field_ready): note it and retry in a fresh process
            case.extra["start_crash_retry"] = (run.stderr or run.detail)[-600:]
            violations.clear()
            case.shot_frames.clear()
            if hasattr(case, "turn_moves"):
                case.turn_moves = []
            if hasattr(case, "occ"):
                case.occ = []
            session.ensure()
        by_species = {}
        for sp, lv in run.levels:
            by_species.setdefault(sp, set()).add(lv)
        ups = {sp: sorted(lvs) for sp, lvs in by_species.items() if len(lvs) > 1}
        if ups:
            case.extra["level_up"] = ups
        if run.final_state is not None:
            case.extra["party_after"] = len(run.final_state.get("party") or [])
        findings = list(pre_findings)
        if run.outcome == "crash":
            findings.append(K.Finding("crash", "fail", f"game crashed: {run.detail}"))
        elif run.outcome in ("softlock", "timeout"):
            f = K.Finding(run.outcome, "fail", run.detail, frame=run.frames)
            f.shot = run.shots.get("stuck")
            findings.append(f)
        elif run.outcome == "plan_error":
            findings.append(K.Finding("battle_not_started", "fail", run.detail))
        for v, count in violations.values():
            f = K.Finding(v.rule, v.severity, f"{v.pair} overlap {v.pct:.1%} ({v.detail}; {count} sample(s))",
                          frame=v.frame, gen5=v.gen5)
            f.shot = v.shot
            f.layout = {"pair": v.pair, "pct": v.pct, "count": count}
            findings.append(f)
        try:
            findings.extend(case.evaluate(run))
        except Exception:
            findings.append(K.Finding("suite_error", "fail", "evaluate() raised: " + traceback.format_exc()[-600:]))

        # evidence PNGs
        res_findings = []
        pngs_done = {}
        frames_shot = sorted(case.shot_frames)
        for i, f in enumerate(findings):
            fj = f.to_json()
            bmp, g = f.shot, f.gen5
            if bmp is None and f.frame is not None and frames_shot and f.severity != "info":
                near = min(frames_shot, key=lambda fr: abs(fr - f.frame))
                if abs(near - f.frame) <= 24:
                    bmp, g2 = case.shot_frames[near]
                    g = g or g2
                    fj["shot_frame"] = near
            if bmp and os.path.exists(bmp) and f.severity != "info":
                if bmp not in pngs_done:
                    png = os.path.join(self.img, f"{uid}_{i:02d}.png")
                    hl = None
                    if hasattr(f, "pair"):
                        hl = None
                    REP.evidence_png(bmp, g, png, points=f.points)
                    pngs_done[bmp] = png
                fj["png"] = pngs_done[bmp]
            if getattr(f, "layout", None):
                fj["layout"] = f.layout
            res_findings.append(fj)
        # moves / stats run against the same test pair every time: their layout findings are
        # reported once in the layout section, not as a fail of every move case
        sev = [f["severity"] for f in res_findings if not (f.get("layout") and case.layer in ("moves", "stats"))]
        status = "fail" if "fail" in sev else ("warn" if "warn" in sev else "pass")
        result = {"id": case.id, "layer": case.layer, "title": case.title, "settings": case.settings.label(),
                  "status": status, "outcome": run.outcome, "result": run.result, "frames": run.frames,
                  "wall": time.time() - t0, "findings": res_findings, "extra": case.extra,
                  "stderr": run.stderr if run.outcome == "crash" else ""}
        # thumbnail / contact sheet
        thumb_src = None
        if case.thumb_frame is not None and case.thumb_frame in case.shot_frames:
            thumb_src = case.shot_frames[case.thumb_frame]
        elif case.shot_frames:
            best = max(case.shot_frames.items(), key=lambda kv: len(C.effect_points(kv[1][1])))
            thumb_src = best[1]
        if thumb_src:
            tp = os.path.join(self.img, f"{uid}_thumb.png")
            REP.thumb_png(thumb_src[0], tp, g=thumb_src[1] if case.layer != "species" else None)
            result["thumb"] = tp
        if status in ("fail", "warn") and len(case.shot_frames) >= 2:
            sel = [case.shot_frames[fr] for fr in frames_shot]
            if len(sel) > 12:
                step = len(sel) / 12.0
                sel = [sel[int(k * step)] for k in range(12)]
            sp = os.path.join(self.img, f"{uid}_sheet.png")
            REP.sheet_png(sel, sp)
            result["sheet"] = sp
        if not self.args.keep_bmp:
            shutil.rmtree(case_dir, ignore_errors=True)
        return result


def worker(runner, q, results, lock, args, wid, progress):
    sessions = {}
    try:
        while True:
            try:
                case = q.get_nowait()
            except queue.Empty:
                return
            label = case.settings.label()
            sess = sessions.get(label)
            if sess is None:
                for s in sessions.values():
                    s.close()
                sessions.clear()
                sess = D.Session(args.game, os.path.join(runner.out, "work", "run"), case.settings, f"g5w{wid}")
                sessions[label] = sess
            try:
                try:
                    sess.ensure()
                except D.SessionDead:
                    sess.ensure()  # one retry on a bad boot
                res = runner.run_case(case, sess)
            except Exception as e:
                res = {"id": case.id, "layer": case.layer, "title": case.title, "settings": label,
                       "status": "fail", "outcome": "suite_error", "frames": 0, "wall": 0, "extra": {},
                       "findings": [{"rule": "suite_error", "severity": "fail", "detail": f"{e}: {traceback.format_exc()[-800:]}"}]}
                sess.close()
            with lock:
                results.append(res)
                progress[0] += 1
                bad = [f["rule"] for f in res["findings"] if f["severity"] == "fail"]
                print(f"[{progress[0]}/{progress[1]}] {res['status']:4s} {res['id']} ({res.get('wall', 0):.1f}s)"
                      + (f"  {sorted(set(bad))}" if bad else ""), flush=True)
    finally:
        for s in sessions.values():
            s.close()


def elevation_rows(results):
    rows = []
    for r in results:
        if r["layer"] != "species":
            continue
        foe = (r.get("extra") or {}).get("foe")
        if not foe:
            continue
        addl = foe.get("addl_y_offset", 0)
        lift = foe.get("lift_px")
        exp = foe.get("expected_lift_px")
        verdict = ""
        if addl >= C.FLOATER_MIN_ADDL_Y and lift is not None:
            verdict = "grounded" if exp is not None and lift < exp else "floats"
        rows.append({"species": foe["species"] + (" (form)" if "_f" in r["id"].split("__")[0] else ""), "addl": addl,
                     "elev": round(foe.get("elev") or 0, 3), "lift": round(lift, 1) if lift is not None else None,
                     "expected": round(exp, 1) if exp is not None else "", "verdict": verdict})
    rows.sort(key=lambda r: (-r["addl"], r["species"]))
    return rows


def layout_rows(results):
    """Layout / occlusion violations grouped by rule, element pair, battlers and HUD."""
    groups = {}
    for r in results:
        foe = player = ""
        sp = (r.get("extra") or {})
        if r["layer"] == "species":
            foe = (sp.get("foe") or {}).get("species", "")
            player = (sp.get("player") or {}).get("species", "")
        for f in r["findings"]:
            lay = f.get("layout")
            if not lay:
                continue
            key = (f["rule"], lay["pair"], r["settings"])
            g = groups.setdefault(key, {"rule": f["rule"], "pair": lay["pair"], "settings": r["settings"],
                                        "severity": f["severity"], "cases": [], "max_pct": 0.0, "png": None,
                                        "species": set()})
            g["cases"].append(r["id"])
            if foe and lay["pair"].startswith("enemy"):
                g["species"].add(foe)
            if player and lay["pair"].startswith("player"):
                g["species"].add(player)
            if lay["pct"] > g["max_pct"]:
                g["max_pct"] = lay["pct"]
                g["png"] = f.get("png") or g["png"]
                g["worst"] = r["id"]
            elif g["png"] is None:
                g["png"] = f.get("png")
    rows = sorted(groups.values(), key=lambda g: ({"fail": 0, "warn": 1}.get(g["severity"], 2), -len(g["cases"])))
    for g in rows:
        g["species"] = sorted(g["species"])
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tier", choices=("smoke", "full", "all"), default="smoke",
                    help="smoke ~2 min; full: every move player->foe, a stratified third foe->player, every species; "
                         "all: every move in both directions")
    ap.add_argument("--game", default=default_game())
    ap.add_argument("--out", default="/tmp/dz/gen5-suite-report")
    ap.add_argument("-j", "--jobs", type=int, default=3)
    ap.add_argument("--layers", default="moves,stats,species,flows", help="comma list of moves,stats,species,flows")
    ap.add_argument("--filter", default="", help="only cases whose id contains this substring")
    ap.add_argument("--scale", type=int, default=4, help="InternalResolutionScale (the owner plays at 4)")
    ap.add_argument("--hud", choices=("pixel", "hd"), default="pixel",
                    help="HUD for the move/stat/species layers; flows always run in both")
    ap.add_argument("--no-interactive-fx", action="store_true")
    ap.add_argument("--move-limit", type=int, default=0, help="stratified subset of N moves (full tier)")
    ap.add_argument("--species-limit", type=int, default=0, help="every k-th species, N total (full tier)")
    ap.add_argument("--keep-bmp", action="store_true", help="keep capture BMPs under <out>/work/shots")
    ap.add_argument("--list", action="store_true", help="list the cases and exit")
    ap.add_argument("--rerun-failed", action="store_true",
                    help="with --update: rerun the cases that crashed, timed out or soft-locked")
    ap.add_argument("--report-only", action="store_true",
                    help="rewrite index.html from <out>/results.json (drops cases that no longer exist)")
    ap.add_argument("--update", action="store_true",
                    help="keep the report in --out and replace only the cases run now (rerun a subset)")
    ap.add_argument("--text-speed", choices=("slow", "mid", "fast"), help="settings matrix: battle text speed")
    ap.add_argument("--battle-scene", choices=("on", "off"), help="settings matrix: battle effects (animations)")
    ap.add_argument("--battle-style", choices=("shift", "set"), help="settings matrix: battle style")
    ap.add_argument("--prj", action="append", default=[], metavar="KEY=VAL",
                    help="settings matrix: a sim_config_prj.ini [General] key, e.g. 60Fps=false (repeatable)")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL",
                    help="settings matrix: extra game env, e.g. SIM_DEBUG_FF_HOLD=1 (repeatable)")
    args = ap.parse_args(argv)

    fx = not args.no_interactive_fx
    spec_extra = {k: v for k, v in (("text_speed", args.text_speed), ("battle_scene", args.battle_scene),
                                    ("battle_style", args.battle_style)) if v}
    prj = dict(kv.split("=", 1) for kv in args.prj)
    env_extra = dict(kv.split("=", 1) for kv in args.env)
    tag = "-".join([f"{k.split('_')[-1]}_{v}" for k, v in spec_extra.items()]
                   + [kv.replace("=", "_") for kv in args.prj + args.env])
    cell = dict(spec_extra=spec_extra, prj=prj, env_extra=env_extra, tag=tag)
    main_st = D.Settings("main", hud_hd=(args.hud == "hd"), scale=args.scale, interactive_fx=fx, **cell)
    alt_st = D.Settings("alt", hud_hd=(args.hud != "hd"), scale=args.scale, interactive_fx=fx, **cell)
    cases = K.build(args.tier, main_st, alt_st, layers=[l for l in args.layers.split(",") if l],
                    move_limit=args.move_limit or None, species_limit=args.species_limit or None)
    if args.filter:
        cases = [c for c in cases if args.filter in c.id]
    if args.report_only:
        import json
        out = os.path.abspath(args.out)
        with open(os.path.join(out, "results.json")) as f:
            old = json.load(f)
        valid = {c.id for c in K.build(old["meta"].get("tier", "full"), main_st, alt_st)} | {cid for cid, _, _ in K.SKIPPED_FLOWS}
        results = [r for r in old["results"] if r["id"] in valid]
        write_reports(out, old["meta"], results)
        print(f"{len(results)} cases -> {os.path.join(out, 'index.html')}")
        return 0
    if args.list:
        for c in cases:
            print(f"{c.layer:8s} {c.settings.label():10s} {c.id}")
        print(f"{len(cases)} cases")
        return 0
    if not os.path.exists(args.game):
        print(f"no game binary at {args.game}", file=sys.stderr)
        return 2
    out = os.path.abspath(args.out)
    previous = []
    prev_wall = 0
    if args.update and os.path.exists(os.path.join(out, "results.json")):
        import json
        with open(os.path.join(out, "results.json")) as f:
            old = json.load(f)
        previous = old.get("results") or []
        prev_wall = (old.get("meta") or {}).get("wall", 0)
        if args.rerun_failed:
            bad = {(r["id"], r.get("settings")) for r in previous
                   if r.get("outcome") in ("crash", "timeout", "softlock", "suite_error", "plan_error")}
            cases = [c for c in cases if (c.id, c.settings.label()) in bad]
            print(f"rerunning {len(cases)} crashed / stuck cases")
    elif os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out, exist_ok=True)
    runner = CaseRunner(args, out)
    t0 = time.time()
    # group by settings so a worker reboots its game only when the HUD changes
    cases.sort(key=lambda c: (c.settings.label(), {"flows": 0, "stats": 1, "moves": 2, "species": 3}[c.layer]))
    q = queue.Queue()
    for c in cases:
        q.put(c)
    results, lock, progress = [], threading.Lock(), [0, len(cases)]
    threads = [threading.Thread(target=worker, args=(runner, q, results, lock, args, i, progress), daemon=True)
               for i in range(max(1, args.jobs))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.time() - t0
    if previous:
        fresh = {(r["id"], r.get("settings")) for r in results}
        re_skip = "flows" in args.layers and not args.filter
        results.extend(r for r in previous if (r["id"], r.get("settings")) not in fresh
                       and not (re_skip and r.get("status") == "skip"))
        wall += prev_wall
    if "flows" in args.layers and not any(r.get("status") == "skip" for r in results):
        for cid, title, reason in K.SKIPPED_FLOWS:
            results.append({"id": cid, "layer": "flows", "title": title, "settings": "-", "status": "skip",
                            "reason": reason, "findings": [], "wall": 0})
    order = {"flows": 0, "stats": 1, "moves": 2, "species": 3}
    results.sort(key=lambda r: (order.get(r["layer"], 9), r["id"], r.get("settings", "")))
    valid = {c.id for c in cases} | {c.id for c in K.build(args.tier, main_st, alt_st)}
    results = [r for r in results if r["id"] in valid or r.get("status") == "skip"]
    try:
        git = subprocess.run(["git", "-C", REPO, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception:
        git = "?"
    meta = {"tier": args.tier, "when": REP.now(), "game": args.game, "git": git, "jobs": args.jobs, "wall": wall,
            "settings": sorted({r.get("settings") for r in results if r.get("settings") not in (None, "-")}),
            "layers": args.layers}
    page = write_reports(out, meta, results)
    shutil.rmtree(os.path.join(out, "work", "shots"), ignore_errors=True)
    if not args.keep_bmp:
        shutil.rmtree(os.path.join(out, "work", "run"), ignore_errors=True)
    n_fail = sum(r["status"] == "fail" for r in results)
    print(f"\n{len(results)} cases: {sum(r['status'] == 'pass' for r in results)} pass, {n_fail} fail, "
          f"{sum(r['status'] == 'warn' for r in results)} warn, {sum(r['status'] == 'skip' for r in results)} skip "
          f"in {wall:.0f}s\nreport: {page}")
    return 1 if n_fail else 0


def write_reports(out, meta, results):
    order = {"flows": 0, "stats": 1, "moves": 2, "species": 3}
    results.sort(key=lambda r: (order.get(r["layer"], 9), r["id"], r.get("settings", "")))
    timings = {"total wall": meta.get("wall", 0)}
    for layer in order:
        timings[f"{layer} (sum of case wall)"] = sum(r.get("wall", 0) for r in results if r["layer"] == layer)
    galleries = []
    sp = [r for r in results if r["layer"] == "species" and r.get("thumb")]
    galleries.append(("Species at rest (foe / player)", [(r["thumb"], r["title"], r["status"]) for r in sp]))
    mv = [r for r in results if r["layer"] == "moves" and r.get("thumb")]
    galleries.append(("Move animations (busiest effect frame)", [(r["thumb"], r["title"], r["status"]) for r in mv]))
    REP.write_json(out, meta, results, timings)
    return REP.write_html(out, meta, results, timings, elevation_rows(results), galleries, layout_rows(results))


if __name__ == "__main__":
    sys.exit(main())
