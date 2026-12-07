#!/usr/bin/env python3
"""Gen 5 battle visual-parity harness (battle.gif vs our build).

  # 1. capture our build (every 2 frames of the Route 202 Tristan battle)
  python3 tools/dazzling/test/parity_gen5/parity_gen5.py capture --game build_macos_release/main --out /tmp/parity
  # 2. side-by-side sheets per reference segment (top row = GIF, bottom row = ours)
  python3 tools/dazzling/test/parity_gen5/parity_gen5.py sheets --ref /tmp/dz/battle.gif --out /tmp/parity [--segment opp_burst] [--ours-anchor N]

Needs ffmpeg. The reference GIF is 30 ms/frame; ours is 2 game frames (33.3 ms) per shot.
Frames are aligned on the first frame of the battle scene ("anchor"): GIF frame 134 and the
first bright frame after our transition's last black frame (override with --ours-anchor).

Layout A (include/battle/battle_gen5_layout.h): battle.gif's 4:3 frame is reproduced in SCENE, the
left 256 px of the 342-px wide canvas.

  # Chimchar vs Starly as the GIF (Tristan with a Starly: his party is Patrat now), from start_battle
  python3 tools/dazzling/test/parity_gen5/parity_gen5.py capture-spec --game build_macos_release/main --out /tmp/parity [--hd]
  # sheets of the SCENE crop, with a third row blending the GIF and ours; each segment aligned on
  # its own timeline event from capture-spec's index.json (reveal, approach, settle, command, move)
  python3 tools/dazzling/test/parity_gen5/parity_gen5.py sheets --ref /tmp/dz/battle.gif --out /tmp/parity --scene
"""
import argparse, glob, os, shutil, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
REF_ANCHOR = 134
REF_DT, OURS_DT = 0.030, 2.0 / 60.0

# name: (first GIF frame, last GIF frame, description)
SEGMENTS = {
    "encounter_flash": (86, 106, "3 white flashes on the overworld"),
    "transition":      (104, 136, "darken/zoom pulse, radial zoom-blur, fade to white"),
    "scene_reveal":    (132, 152, "white dissolves into the arena; camera swoop with roll"),
    "trainer_intro":   (146, 170, "black silhouette, pull back, fade to colour"),
    "party_tray":      (166, 190, "tray slides in, balls roll in; challenged textbox"),
    "opp_throw":       (240, 268, "tray out; multi-frame front throw"),
    "opp_ball":        (260, 282, "trainer fades in place; ball arc and spin"),
    "opp_burst":       (274, 302, "puff, ray streaks, glow, orbs"),
    "opp_materialize": (292, 320, "white silhouette + halo -> colour -> drop to mat"),
    "opp_hud":         (314, 330, "enemy healthbox slides in"),
    "cam_to_player":   (324, 356, "pan to low wide shot behind player mat; tray; trainer slides in"),
    "go_throw":        (350, 374, "Go! text; 5-frame back throw; tray out"),
    "player_ball":     (370, 400, "high arc; trainer fades in place"),
    "player_burst":    (398, 426, "burst, larger"),
    "player_materialize": (418, 446, "back sprite white + halo -> colour -> drop"),
    "settle":          (442, 466, "swoop to home over-shoulder; player HUD in; no shake"),
    "command_idle":    (458, 520, "What will X do? idle drift"),
    "move_camera":     (520, 718, "HUD/textbox hidden during moves; attacker/target shots"),
}


# Layout A: SCENE is x [0, 256) of the 342-px wide canvas
SCENE_FRAC = 256.0 / 342.0
# GIF frames of the timeline events capture-spec records (index.json "events")
EVENT_REF = {"reveal": REF_ANCHOR, "approach": 326, "settle": 446, "command": 470, "move": 651}
SEG_EVENT = {
    "cam_to_player": "approach", "go_throw": "approach", "player_ball": "approach",
    "player_burst": "settle", "player_materialize": "settle", "settle": "settle",
    "command_idle": "command", "move_camera": "move",
}
TRISTAN_STARLY_SPEC = {
    "battle_type": "trainer", "trainer_id": 1, "seed": 7, "background": 0,
    "player": [{"species": "SPECIES_CHIMCHAR", "level": 6, "moves": ["MOVE_SCRATCH", "MOVE_LEER", "MOVE_EMBER"]}],
    "opponent": [{"species": "SPECIES_STARLY", "level": 5, "moves": ["MOVE_QUICK_ATTACK", "MOVE_GROWL"]}],
}


def capture_spec(args):
    """start_battle Tristan with a Starly, a shot every 2 frames through the intro, the command
    menu (held --hold frames), Scratch and the next command menu; index.json has the timeline
    events (first shot of each) for sheets."""
    import json
    sys.path.insert(0, os.path.join(REPO, "tools", "dazzling", "test"))
    from gen5 import driver as D
    out = os.path.abspath(args.out)
    ours = os.path.join(out, "ours")
    shutil.rmtree(ours, ignore_errors=True)
    os.makedirs(ours)
    spec_path = os.path.join(out, "spec.json")
    if args.spec:
        shutil.copy(args.spec, spec_path)
    else:
        with open(spec_path, "w") as f:
            json.dump(TRISTAN_STARLY_SPEC, f, indent=1)
    s = D.Session(args.game, os.path.join(out, "work"), D.Settings("parity", hud_hd=args.hd), "parity")
    s.ensure()
    s.wait_field()
    s.cmd({"cmd": "start_battle", "spec_path": spec_path})
    events, shots, i, frame, menu_at, decided_at = {}, [], 0, 0, None, None
    prev_eye = None
    while frame < 12000:
        s.cmd({"cmd": "step", "frames": 2})
        frame += 2
        st = s.state()
        g = s.inspect("gen5") if st.get("app") == "battle" else {}
        cam = g.get("cam") or {}
        s.screenshot(os.path.join(ours, f"c{i:04d}.bmp"))
        waiting = bool((st.get("battle") or {}).get("waiting"))
        eye = cam.get("eye")
        if g.get("active") and "reveal" not in events and cam.get("phase") not in (None, "idle"):
            events["reveal"] = i
        if "reveal" in events and prev_eye and eye and eye != prev_eye:
            if "approach" not in events and cam.get("phase") == "intro" and i - events["reveal"] > 60:
                events["approach"] = i - 1
            if "approach" in events and "settle" not in events and i - events["approach"] > 30 and eye[2] < prev_eye[2]:
                events["settle"] = i - 1
        if cam.get("menu_open") and "command" not in events:
            events["command"] = i
        if cam.get("close_up") and "move" not in events:
            events["move"] = i
        shots.append({"i": i, "frame": frame, "app": st.get("app"), "phase": cam.get("phase"), "menu": cam.get("menu_open"),
                      "eye": eye, "tgt": cam.get("tgt")})
        prev_eye = eye
        i += 1
        if waiting and menu_at is None:
            menu_at = i
        if menu_at is not None and decided_at is None and i - menu_at >= args.hold // 2:
            s.cmd({"cmd": "battle_decide", "battler": 0, "action": "move", "move": "MOVE_SCRATCH"})
            decided_at = i
        if decided_at is not None and (i - decided_at > 500 // 2 or st.get("app") != "battle"):
            break
    s.close()
    with open(os.path.join(out, "index.json"), "w") as f:
        json.dump({"events": events, "shots": shots}, f, indent=0)
    print(f"{i} frames -> {ours}; events {events}")


def run(cmd, **kw):
    print("+", " ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, check=True, **kw)


def bmp_mean(path):
    with open(path, "rb") as f:
        data = f.read()
    off = struct.unpack_from("<I", data, 10)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    px = data[off:]
    bpb = bpp // 8
    npx = len(px) // bpb
    step = max(1, npx // 20000)
    total = count = 0
    for i in range(0, npx, step):
        o = i * bpb
        total += px[o] + px[o + 1] + px[o + 2]
        count += 3
    return total / max(1, count), (w, abs(h), bpp)


def capture(args):
    out = os.path.abspath(args.out)
    work = os.path.join(out, "work")
    shutil.rmtree(work, ignore_errors=True)
    run([sys.executable, os.path.join(REPO, "tools/dazzling/test/run.py"), "--game", args.game,
         "--scenarios-dir", HERE, "--work-root", work, "--no-health-checks", "--timeout", "1500", "-j", "1"])
    shots = sorted(glob.glob(os.path.join(work, "*", "c[0-9][0-9][0-9][0-9].bmp")))
    ours = os.path.join(out, "ours")
    shutil.rmtree(ours, ignore_errors=True)
    os.makedirs(ours)
    for p in shots:
        shutil.move(p, os.path.join(ours, os.path.basename(p)))
    print(f"{len(shots)} frames -> {ours}")


def detect_anchor(ours):
    """First bright frame after the last black frame of the overworld->battle transition."""
    files = sorted(glob.glob(os.path.join(ours, "c*.bmp")))
    means = [bmp_mean(p)[0] for p in files]
    blacks = [i for i, m in enumerate(means) if m < 8]
    if not blacks:
        return 0
    # the transition's black run is the last one before the battle; ignore the boot fade-in at 0
    last_black = blacks[-1]
    for i in range(last_black + 1, len(means)):
        if means[i] > 40:
            return i
    return last_black + 1


def sheets(args):
    out = os.path.abspath(args.out)
    ref_dir = os.path.join(out, "ref")
    if not os.path.isdir(ref_dir) or not os.listdir(ref_dir):
        os.makedirs(ref_dir, exist_ok=True)
        run(["ffmpeg", "-v", "error", "-y", "-i", args.ref, "-fps_mode", "passthrough", os.path.join(ref_dir, "f%04d.png")])
    ours = os.path.join(out, "ours")
    nours = len(glob.glob(os.path.join(ours, "c*.bmp")))
    events = {}
    if os.path.exists(os.path.join(out, "index.json")):
        import json
        with open(os.path.join(out, "index.json")) as f:
            events = json.load(f).get("events") or {}
    anchor = args.ours_anchor if args.ours_anchor is not None else events.get("reveal", None)
    if anchor is None:
        anchor = detect_anchor(ours)
    print(f"ours anchor = c{anchor:04d} (GIF anchor f{REF_ANCHOR})")
    sdir = os.path.join(out, "sheets")
    os.makedirs(sdir, exist_ok=True)
    names = [args.segment] if args.segment else list(SEGMENTS)
    for name in names:
        a, b, desc = SEGMENTS[name]
        step = max(2, (b - a) // 10)
        ref_frames = list(range(a, b + 1, step))[:10]
        inputs, labels = [], []
        for rf in ref_frames:
            inputs.append(os.path.join(ref_dir, f"f{rf + 1:04d}.png"))  # ffmpeg numbers from 1
        ev = SEG_EVENT.get(name)
        if args.ours_anchor is None and ev in events:
            seg_anchor, seg_ref = events[ev], EVENT_REF[ev]
        else:
            seg_anchor, seg_ref = anchor, REF_ANCHOR
        for rf in ref_frames:
            oi = seg_anchor + round((rf - seg_ref) * REF_DT / OURS_DT) + args.ours_shift
            oi = min(max(oi, 0), nours - 1)
            inputs.append(os.path.join(ours, f"c{oi:04d}.bmp"))
        n = len(ref_frames)
        cmd = ["ffmpeg", "-v", "error", "-y"]
        for p in inputs:
            cmd += ["-i", p]
        fc = []
        rows = 3 if args.scene else 2
        for i in range(2 * n):
            src = f"[{i}]"
            if args.scene and i >= n:
                # ours: the SCENE crop (x [0, 256) of the 342-wide canvas), at the GIF's 4:3
                src = f"[{i}]crop=iw*{SCENE_FRAC:.6f}:ih:0:0,"
            else:
                src = f"[{i}]"
            if args.scene:
                fc.append(f"{src}scale=320:240,setsar=1,split[v{i}][w{i}]" if src.endswith(",")
                          else f"{src}scale=320:240,setsar=1,split[v{i}][w{i}]")
            else:
                fc.append(f"{src}scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2:color=black[v{i}]")
        cell_h = 242 if args.scene else 182
        nin = rows * n
        if args.scene:
            for i in range(n):
                fc.append(f"[w{i}][w{i + n}]blend=all_mode=average[b{i}]")
        labels = [f"[v{i}]" for i in range(2 * n)] + ([f"[b{i}]" for i in range(n)] if args.scene else [])
        layout = "|".join([f"{(i % n) * 322}_{(i // n) * cell_h}" for i in range(nin)])
        fc.append("".join(labels) + f"xstack=inputs={nin}:layout={layout}:fill=red")
        dst = os.path.join(sdir, f"{name}.png")
        run(cmd + ["-filter_complex", ";".join(fc), dst])
        print(f"{name}: GIF f{a}-f{b} ({desc}) -> {dst}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("--game", default="build_macos_release/main")
    c.add_argument("--out", required=True)
    s = sub.add_parser("sheets")
    s.add_argument("--ref", default=os.path.expanduser("/tmp/dz/battle.gif"))
    s.add_argument("--out", required=True)
    s.add_argument("--segment", choices=list(SEGMENTS))
    s.add_argument("--ours-anchor", type=int)
    s.add_argument("--ours-shift", type=int, default=0, help="extra frame shift for ours (to align a later segment)")
    s.add_argument("--scene", action="store_true", help="layout A: compare the SCENE crop and add a blend row")
    cs = sub.add_parser("capture-spec")
    cs.add_argument("--game", default="build_macos_release/main")
    cs.add_argument("--out", required=True)
    cs.add_argument("--spec", help="a start_battle spec (default: Tristan with a Starly vs Chimchar)")
    cs.add_argument("--hd", action="store_true", help="the HD HUD (SIM_FX_HUDHD=1)")
    cs.add_argument("--hold", type=int, default=120, help="frames at the first command menu")
    a = ap.parse_args()
    {"capture": capture, "sheets": sheets, "capture-spec": capture_spec}[a.cmd](a)


if __name__ == "__main__":
    main()
