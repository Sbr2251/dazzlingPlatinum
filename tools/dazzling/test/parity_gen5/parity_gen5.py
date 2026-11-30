#!/usr/bin/env python3
"""Gen 5 battle visual-parity harness (battle.gif vs our build).

  # 1. capture our build (every 2 frames of the Route 202 Tristan battle)
  python3 tools/dazzling/test/parity_gen5/parity_gen5.py capture --game build_macos_release/main --out /tmp/parity
  # 2. side-by-side sheets per reference segment (top row = GIF, bottom row = ours)
  python3 tools/dazzling/test/parity_gen5/parity_gen5.py sheets --ref /tmp/dz/battle.gif --out /tmp/parity [--segment opp_burst] [--ours-anchor N]

Needs ffmpeg. The reference GIF is 30 ms/frame; ours is 2 game frames (33.3 ms) per shot.
Frames are aligned on the first frame of the battle scene ("anchor"): GIF frame 134 and the
first bright frame after our transition's last black frame (override with --ours-anchor).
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
    anchor = args.ours_anchor if args.ours_anchor is not None else detect_anchor(ours)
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
        for rf in ref_frames:
            oi = anchor + round((rf - REF_ANCHOR) * REF_DT / OURS_DT) + args.ours_shift
            oi = min(max(oi, 0), nours - 1)
            inputs.append(os.path.join(ours, f"c{oi:04d}.bmp"))
        n = len(ref_frames)
        cmd = ["ffmpeg", "-v", "error", "-y"]
        for p in inputs:
            cmd += ["-i", p]
        fc = []
        for i in range(2 * n):
            fc.append(f"[{i}]scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2:color=black[v{i}]")
        layout = "|".join([f"{(i % n) * 322}_{(i // n) * 182}" for i in range(2 * n)])
        fc.append("".join(f"[v{i}]" for i in range(2 * n)) + f"xstack=inputs={2 * n}:layout={layout}:fill=red")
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
    a = ap.parse_args()
    {"capture": capture, "sheets": sheets}[a.cmd](a)


if __name__ == "__main__":
    main()
