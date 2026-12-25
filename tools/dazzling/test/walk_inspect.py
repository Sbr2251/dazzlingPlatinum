#!/usr/bin/env python3
"""Live Metal GPU tile-by-tile seam-walk and visual defect verifier.

Boots build_macos/main with Metal GPU + TexPack + Gen5 Camera, warps to a route
start, walks tile-by-tile across chunk seams and landmarks, and asserts:
  1. Camera continuity (|delta_yaw| <= 10 deg/step, |yaw| <= 25 deg outdoor,
     |delta_pitch| <= 15 deg/step).
  2. Valid map headers (never MAP_HEADER_EVERYWHERE).
  3. No black-void seam strips in the 3D playfield interior of full-res PNGs.

Usage:
  python3 tools/dazzling/test/walk_inspect.py --route verity_bluffs --out-dir /tmp/walk_vb
  python3 tools/dazzling/test/walk_inspect.py --self-test
"""

import argparse
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
GEN5_DIR = os.path.join(HERE, "gen5")
if GEN5_DIR not in sys.path:
    sys.path.insert(0, GEN5_DIR)

import run as R  # noqa: E402
import driver as D  # noqa: E402

try:
    from PIL import Image  # type: ignore
except ImportError:
    Image = None


# ---------------------------------------------------------------------------
# Camera & map assertions
# ---------------------------------------------------------------------------

MAX_STEP_YAW_DELTA_DEG = 10.0
MAX_OUTDOOR_ABS_YAW_DEG = 25.0
MAX_STEP_PITCH_DELTA_DEG = 15.0


def wrap_angle_deg(deg):
    """Wrap angle in degrees to [-180, 180)."""
    return (deg + 180.0) % 360.0 - 180.0


def shortest_angle_delta_deg(prev_deg, cur_deg):
    """Signed shortest angular difference cur - prev in [-180, 180)."""
    return wrap_angle_delta(cur_deg - prev_deg)


def wrap_angle_delta(delta):
    return (delta + 180.0) % 360.0 - 180.0


def _s16(val):
    val = int(val) & 0xFFFF
    return val - 0x10000 if val >= 0x8000 else val


def extract_camera_telemetry(state, cam_inspect=None):
    """Extract normalized camera telemetry dict from state() or inspect('camera')."""
    cam = state.get("camera")
    if isinstance(cam, dict) and "yaw_deg" in cam and "pitch_deg" in cam:
        return {
            "pitch_deg": float(cam["pitch_deg"]),
            "yaw_deg": float(cam["yaw_deg"]),
            "roll_deg": float(cam.get("roll_deg", 0.0)),
            "distance": float(cam.get("distance", 0.0)),
            "fov_deg": float(cam.get("fov_deg", 0.0)),
        }
    if not isinstance(cam_inspect, dict) or not cam_inspect.get("active", True):
        return None
    if "yaw_deg" in cam_inspect and "pitch_deg" in cam_inspect:
        return {
            "pitch_deg": float(cam_inspect["pitch_deg"]),
            "yaw_deg": float(cam_inspect["yaw_deg"]),
            "roll_deg": float(cam_inspect.get("roll_deg", 0.0)),
            "distance": float(cam_inspect.get("distance_tiles", cam_inspect.get("distance", 0.0) / 4096.0)),
            "fov_deg": float(cam_inspect.get("fov_deg", 0.0)),
        }
    ang = cam_inspect.get("angle")
    if isinstance(ang, (list, tuple)) and len(ang) >= 3:
        return {
            "pitch_deg": _s16(ang[0]) * 360.0 / 65536.0,
            "yaw_deg": _s16(ang[1]) * 360.0 / 65536.0,
            "roll_deg": _s16(ang[2]) * 360.0 / 65536.0,
            "distance": float(cam_inspect.get("distance", 0)) / 4096.0,
            "fov_deg": float(cam_inspect.get("fov_y", 0)) * 360.0 / 65536.0,
        }
    return None


def check_camera_continuity(prev_cam, cur_cam, outdoor=True):
    """Return list of failure strings if camera continuity or outdoor yaw bounds fail."""
    errors = []
    if cur_cam is None:
        return ["camera telemetry unavailable"]
    abs_yaw = abs(wrap_angle_deg(cur_cam["yaw_deg"]))
    if outdoor and abs_yaw > MAX_OUTDOOR_ABS_YAW_DEG:
        errors.append(
            f"outdoor |yaw_deg|={abs_yaw:.2f} deg exceeds {MAX_OUTDOOR_ABS_YAW_DEG:.1f} deg "
            f"(raw yaw={cur_cam['yaw_deg']:.2f})"
        )
    if prev_cam is not None:
        dyaw = abs(shortest_angle_delta_deg(prev_cam["yaw_deg"], cur_cam["yaw_deg"]))
        dpitch = abs(shortest_angle_delta_deg(prev_cam["pitch_deg"], cur_cam["pitch_deg"]))
        if dyaw > MAX_STEP_YAW_DELTA_DEG:
            errors.append(
                f"step |delta_yaw|={dyaw:.2f} deg exceeds {MAX_STEP_YAW_DELTA_DEG:.1f} deg "
                f"({prev_cam['yaw_deg']:.2f} -> {cur_cam['yaw_deg']:.2f})"
            )
        if dpitch > MAX_STEP_PITCH_DELTA_DEG:
            errors.append(
                f"step |delta_pitch|={dpitch:.2f} deg exceeds {MAX_STEP_PITCH_DELTA_DEG:.1f} deg "
                f"({prev_cam['pitch_deg']:.2f} -> {cur_cam['pitch_deg']:.2f})"
            )
    return errors


def check_map_header(state):
    """Return failure string if current map is MAP_HEADER_EVERYWHERE, else None."""
    m = state.get("map")
    if m == "MAP_HEADER_EVERYWHERE":
        player = state.get("player") or {}
        return f"walked onto MAP_HEADER_EVERYWHERE at ({player.get('x')}, {player.get('z')})"
    return None


# ---------------------------------------------------------------------------
# Image I/O and Black-Void Seam Strip Detector
# ---------------------------------------------------------------------------

def load_rgb(path):
    """Load an image file (PNG or BMP) and return (w, h, rgb_bytes)."""
    if Image is not None:
        with Image.open(path) as im:
            rgb_im = im.convert("RGB")
            return rgb_im.width, rgb_im.height, rgb_im.tobytes()
    return R.load_image(path)


def save_rgb_png(path, w, h, rgb):
    """Save (w, h, rgb_bytes) as a full-resolution PNG."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if Image is not None:
        im = Image.frombytes("RGB", (w, h), rgb)
        im.save(path, format="PNG")
    else:
        R.save_png(path, w, h, rgb)


def convert_bmp_to_png(bmp_path, png_path):
    w, h, rgb = load_rgb(bmp_path)
    save_rgb_png(png_path, w, h, rgb)
    return w, h, rgb


def _merge_bands(bands):
    """Merge overlapping/adjacent findings of the same orientation."""
    out = []
    for b in bands:
        x0, y0, x1, y1 = b["bbox"]
        merged = False
        for prev in out:
            if prev["orientation"] != b["orientation"]:
                continue
            px0, py0, px1, py1 = prev["bbox"]
            if not (x1 < px0 - 1 or x0 > px1 + 1 or y1 < py0 - 1 or y0 > py1 + 1):
                prev["bbox"] = [min(px0, x0), min(py0, y0), max(px1, x1), max(py1, y1)]
                merged = True
                break
        if not merged:
            out.append(dict(b))
    return out


def detect_black_void_strips(w, h, rgb):
    """Detect contiguous horizontal or vertical pure/near-black void bands.

    Excludes:
      - Top 6% and bottom 6% letterbox bars
      - Top-left HUD popup box (x < 35% width and y < 18% height)

    Thresholds:
      - Black pixel: R <= 4 and G <= 4 and B <= 4
      - Horizontal band: >= 14% of frame width continuously across >= 4 consecutive rows
      - Vertical band: >= 18% of frame height continuously across >= 4 consecutive cols

    Returns list of dicts: {"orientation": "horizontal"|"vertical", "bbox": [x0, y0, x1, y1]}.
    """
    if w <= 0 or h <= 0:
        return []
    y_min = int(h * 0.06)
    y_max = int(h * 0.94)
    if y_max <= y_min:
        return []

    hud_w = int(w * 0.54)
    hud_h = int(h * 0.21)

    min_h_run = max(1, int(math.ceil(0.14 * w)))
    min_h_rows = 4
    min_v_run = max(1, int(math.ceil(0.18 * h)))
    min_v_cols = 4

    # Build per-row boolean mask for the interior rows [y_min, y_max)
    # Using a bytearray mask (0 or 1) per row for fast indexing.
    stride = w * 3
    interior_h = y_max - y_min
    row_masks = []
    for y in range(y_min, y_max):
        base = y * stride
        mask = bytearray(w)
        row_bytes = rgb[base:base + stride]
        x_start = hud_w if y < hud_h else 0
        for x in range(x_start, w):
            i = x * 3
            if row_bytes[i] <= 4 and row_bytes[i + 1] <= 4 and row_bytes[i + 2] <= 4:
                mask[x] = 1
        row_masks.append(mask)

    findings = []

    # --- Horizontal bands: contiguous runs >= min_h_run across >= 4 consecutive rows ---
    active_h = []  # dicts: {ox0, ox1, bx0, bx1, y0, y1}
    for rel_y, mask in enumerate(row_masks):
        y = y_min + rel_y
        runs = []
        x = 0
        while x < w:
            idx = mask.find(1, x)
            if idx < 0:
                break
            end = mask.find(0, idx)
            if end < 0:
                end = w
            if end - idx >= min_h_run:
                runs.append((idx, end - 1))
            x = end

        next_active = []
        used_runs = set()
        for band in active_h:
            matched = False
            for r_idx, (rx0, rx1) in enumerate(runs):
                ov0 = max(band["ox0"], rx0)
                ov1 = min(band["ox1"], rx1)
                if ov1 - ov0 + 1 >= min_h_run:
                    next_active.append({
                        "ox0": ov0,
                        "ox1": ov1,
                        "bx0": min(band["bx0"], rx0),
                        "bx1": max(band["bx1"], rx1),
                        "y0": band["y0"],
                        "y1": y,
                    })
                    used_runs.add(r_idx)
                    matched = True
                    break
            if not matched:
                if band["y1"] - band["y0"] + 1 >= min_h_rows:
                    findings.append({
                        "orientation": "horizontal",
                        "bbox": [band["bx0"], band["y0"], band["bx1"], band["y1"]],
                    })
        for r_idx, (rx0, rx1) in enumerate(runs):
            if r_idx not in used_runs:
                next_active.append({
                    "ox0": rx0, "ox1": rx1,
                    "bx0": rx0, "bx1": rx1,
                    "y0": y, "y1": y,
                })
        active_h = next_active

    for band in active_h:
        if band["y1"] - band["y0"] + 1 >= min_h_rows:
            findings.append({
                "orientation": "horizontal",
                "bbox": [band["bx0"], band["y0"], band["bx1"], band["y1"]],
            })

    # --- Vertical bands: contiguous runs >= min_v_run across >= 4 consecutive cols ---
    active_v = []  # dicts: {oy0, oy1, by0, by1, x0, x1}
    for x in range(w):
        runs = []
        ry = 0
        while ry < interior_h:
            while ry < interior_h and not row_masks[ry][x]:
                ry += 1
            if ry >= interior_h:
                break
            ry_start = ry
            while ry < interior_h and row_masks[ry][x]:
                ry += 1
            if ry - ry_start >= min_v_run:
                runs.append((y_min + ry_start, y_min + ry - 1))

        next_active = []
        used_runs = set()
        for band in active_v:
            matched = False
            for r_idx, (ry0, ry1) in enumerate(runs):
                ov0 = max(band["oy0"], ry0)
                ov1 = min(band["oy1"], ry1)
                if ov1 - ov0 + 1 >= min_v_run:
                    next_active.append({
                        "oy0": ov0,
                        "oy1": ov1,
                        "by0": min(band["by0"], ry0),
                        "by1": max(band["by1"], ry1),
                        "x0": band["x0"],
                        "x1": x,
                    })
                    used_runs.add(r_idx)
                    matched = True
                    break
            if not matched:
                if band["x1"] - band["x0"] + 1 >= min_v_cols:
                    findings.append({
                        "orientation": "vertical",
                        "bbox": [band["x0"], band["by0"], band["x1"], band["by1"]],
                    })
        for r_idx, (ry0, ry1) in enumerate(runs):
            if r_idx not in used_runs:
                next_active.append({
                    "oy0": ry0, "oy1": ry1,
                    "by0": ry0, "by1": ry1,
                    "x0": x, "x1": x,
                })
        active_v = next_active

    for band in active_v:
        if band["x1"] - band["x0"] + 1 >= min_v_cols:
            findings.append({
                "orientation": "vertical",
                "bbox": [band["x0"], band["by0"], band["x1"], band["by1"]],
            })

    return _merge_bands(findings)


# ---------------------------------------------------------------------------
# Named Walkthrough Routes
# ---------------------------------------------------------------------------

ROUTES = {
    "verity_bluffs": {
        "outdoor": True,
        # beaten already, so nobody stops the walk
        "flags": ["FLAG_DEFEATED_TRAINER_" + t for t in (
            "BIRD_KEEPER_MARLA", "FISHERMAN_OSWIN", "TUBER_PIPPA", "CAMPER_FELIX", "HIKER_BRAM", "AROMA_LADY_ROWENA")],
        "segments": [
            {
                "type": "warp",
                "label": "Verity Bluffs, top of the tower stair",
                "map": "MAP_HEADER_VERITY_BLUFFS",
                "x": 46,
                "z": 661,
                "dir": "DIR_NORTH",
            },
            {"type": "walk", "label": "Overlook", "dir": "UP", "tiles": 5, "landmarks": [{"name": "01_sea_overlook", "when": {"z_le": 656}}]},
            {"type": "walk", "label": "to (59, 656)", "dir": "RIGHT", "tiles": 13, "landmarks": []},
            {"type": "walk", "label": "to (59, 655)", "dir": "UP", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "to (60, 655)", "dir": "RIGHT", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "Stairs to the brow", "dir": "UP", "tiles": 9, "landmarks": [{"name": "02_brow", "when": {"z_le": 646}}]},
            {"type": "walk", "label": "Ramp to the crest", "dir": "RIGHT", "tiles": 10, "landmarks": [{"name": "03_crest", "when": {"x_ge": 70}}]},
            {"type": "walk", "label": "to (70, 656)", "dir": "DOWN", "tiles": 10, "landmarks": []},
            {"type": "walk", "label": "High bridge", "dir": "RIGHT", "tiles": 19, "landmarks": [{"name": "04_falls_bridge", "when": {"x_ge": 89}}]},
            {"type": "walk", "label": "to (89, 653)", "dir": "UP", "tiles": 3, "landmarks": []},
            {"type": "walk", "label": "to (98, 653)", "dir": "RIGHT", "tiles": 9, "landmarks": []},
            {"type": "walk", "label": "to (98, 659)", "dir": "DOWN", "tiles": 6, "landmarks": []},
            {"type": "walk", "label": "Ramp into the cove", "dir": "RIGHT", "tiles": 7, "landmarks": [{"name": "05_cove_ramp", "when": {"x_ge": 105}}]},
            {"type": "walk", "label": "to (105, 657)", "dir": "UP", "tiles": 2, "landmarks": []},
            {"type": "walk", "label": "to (106, 657)", "dir": "RIGHT", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "to (106, 656)", "dir": "UP", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "Healer's cottage", "dir": "RIGHT", "tiles": 10, "landmarks": [{"name": "06_cottage", "when": {"x_ge": 116}}]},
            {"type": "walk", "label": "to (116, 657)", "dir": "DOWN", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "to (117, 657)", "dir": "RIGHT", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "to (117, 659)", "dir": "DOWN", "tiles": 2, "landmarks": []},
            {"type": "walk", "label": "to (118, 659)", "dir": "RIGHT", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "to (118, 661)", "dir": "DOWN", "tiles": 2, "landmarks": []},
            {"type": "walk", "label": "Ramp out of the cove", "dir": "RIGHT", "tiles": 17, "landmarks": [{"name": "07_cliff_road", "when": {"x_ge": 135}}]},
            {"type": "walk", "label": "to (135, 653)", "dir": "UP", "tiles": 8, "landmarks": []},
            {"type": "walk", "label": "to (134, 653)", "dir": "LEFT", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "to (134, 652)", "dir": "UP", "tiles": 1, "landmarks": []},
            {"type": "walk", "label": "Windmill Hill, middle leg", "dir": "LEFT", "tiles": 8, "landmarks": [{"name": "08_switchback", "when": {"x_le": 126}}]},
            {"type": "walk", "label": "to (126, 648)", "dir": "UP", "tiles": 4, "landmarks": []},
            {"type": "walk", "label": "Windmill Hill, summit", "dir": "RIGHT", "tiles": 19, "landmarks": [{"name": "09_windmill", "when": {"x_ge": 145}}]},
            {"type": "walk", "label": "Stairs down the shoulder", "dir": "DOWN", "tiles": 15, "landmarks": [{"name": "10_shoulder", "when": {"z_ge": 663}}]},
            {"type": "walk", "label": "to (151, 663)", "dir": "RIGHT", "tiles": 6, "landmarks": []},
            {"type": "walk", "label": "Floaroma gate", "dir": "UP", "tiles": 5, "landmarks": [{"name": "11_floaroma_gate", "when": {"z_le": 658}}]},
        ],
    },
}


# ---------------------------------------------------------------------------
# Live Walk Engine
# ---------------------------------------------------------------------------

PERPENDICULAR_DETOURS = {
    "UP": ("LEFT", "RIGHT"),
    "DOWN": ("RIGHT", "LEFT"),
    "LEFT": ("UP", "DOWN"),
    "RIGHT": ("DOWN", "UP"),
}


def _match_when(when, x, z, map_name):
    if "z_le" in when and z > when["z_le"]:
        return False
    if "z_ge" in when and z < when["z_ge"]:
        return False
    if "x_ge" in when and x < when["x_ge"]:
        return False
    if "x_le" in when and x > when["x_le"]:
        return False
    if "map" in when and map_name != when["map"]:
        return False
    return True


def _warp_with_retry(session, map_name, x, z, dir_name, budget_frames=1800):
    waited = 0
    while waited < budget_frames:
        if not session.wait_field(budget=600):
            raise RuntimeError(f"field not ready before warp to {map_name} ({x}, {z})")
        reply = session.client.cmd(
            {"cmd": "warp", "map": map_name, "x": x, "z": z, "dir": dir_name, "_expect_error": True}
        )
        if reply.get("ok") is not False:
            break
        session.cmd({"cmd": "step", "frames": 20})
        waited += 20
    else:
        raise RuntimeError(f"warp to {map_name} ({x}, {z}) timed out")
    session.cmd({"cmd": "step", "frames": 60})
    if not session.wait_field(budget=1200):
        raise RuntimeError(f"field not ready after warp to {map_name} ({x}, {z})")
    return session.state()


def _flee_unexpected_battle(session, max_steps=120):
    """If a trainer/wild battle triggers mid-walk, step/press B or run until back in field."""
    for _ in range(max_steps):
        st = session.state()
        if st.get("app") == "field":
            session.wait_field(budget=600)
            return True
        if st.get("app") == "battle" and (st.get("battle") or {}).get("waiting"):
            session.cmd({"cmd": "battle_decide", "battler": 0, "action": "run", "_expect_error": True})
        session.cmd({"cmd": "press", "keys": ["B"], "frames": 8})
        session.cmd({"cmd": "step", "frames": 24})
    return False


def _step_tile(session, direction, hold_frames=16, settle_frames=4):
    """Press a directional key for one tile step and let it settle."""
    session.cmd({"cmd": "press", "keys": [direction], "frames": hold_frames})
    if settle_frames > 0:
        session.cmd({"cmd": "step", "frames": settle_frames})
    st = session.state()
    if st.get("app") == "battle":
        _flee_unexpected_battle(session)
        st = session.state()
    elif not st.get("field_ready", True) or st.get("script") is not None:
        # Dismiss signposts/popups or finish map-entry transitions
        session.wait_field(budget=600)
        st = session.state()
    return st


def run_walk(game_path, route_name, out_dir, scale=4, scan_every=1, save_path=None):
    if route_name not in ROUTES:
        raise ValueError(f"unknown route {route_name!r}; available: {sorted(ROUTES)}")
    route = ROUTES[route_name]
    outdoor = bool(route.get("outdoor", True))

    os.makedirs(out_dir, exist_ok=True)
    work_root = tempfile.mkdtemp(prefix="dz-walk-")
    settings = D.Settings(
        name=f"walk_{route_name}",
        scale=scale,
        interactive_fx=True,
        env_extra={
            "SIM_RENDERER": "gpu",
            "SIM_FX_TEXPACK": "1",
            "SIM_FX_GEN5_CAMERA": "1",
            "SIM_HEADLESS_INTERACTIVE_FX": "1",
        },
    )
    session = D.Session(game_path, work_root, settings, f"walk_{route_name}")
    steps_log = []
    failures = []
    landmarks_captured = {}
    step_idx = 0

    try:
        # Boot into field
        if save_path:
            D.FIXTURE_SAVE_OVERRIDE = save_path
        session.boot()
        if save_path and os.path.abspath(save_path) != os.path.abspath(D.FIXTURE_SAVE):
            session.cmd({"cmd": "import_save", "path": save_path})
            session.cmd({"cmd": "step", "frames": 900})
            for _ in range(8):
                session.cmd({"cmd": "press", "keys": ["A"], "frames": 10})
                session.cmd({"cmd": "step", "frames": 290})
            session.cmd({"cmd": "step", "frames": 600})

        for flag in route.get("flags") or ():
            session.cmd({"cmd": "set_flag", "name": flag, "value": True})

        prev_cam = None
        for seg in route["segments"]:
            if seg["type"] == "warp":
                st = _warp_with_retry(session, seg["map"], seg["x"], seg["z"], seg.get("dir", "DIR_SOUTH"))
                prev_cam = None  # Warp resets camera
                cam_insp = session.inspect("camera")
                cam = extract_camera_telemetry(st, cam_insp)
                player = st.get("player") or {}
                print(
                    f"[WARP] {seg['label']} -> {st.get('map')} ({player.get('x')}, {player.get('z')}) "
                    f"cam={cam}",
                    flush=True,
                )
                prev_cam = cam
                continue

            if seg["type"] != "walk":
                raise ValueError(f"unknown segment type: {seg['type']}")

            direction = seg["dir"]
            max_tiles = int(seg["tiles"])
            landmarks = list(seg.get("landmarks") or [])
            print(f"[WALK] {seg['label']} (dir={direction}, max_tiles={max_tiles})", flush=True)

            st = session.state()
            for _ in range(max_tiles):
                prev_p = st.get("player") or {}
                px, pz = prev_p.get("x"), prev_p.get("z")

                st = _step_tile(session, direction)
                cur_p = st.get("player") or {}
                cx, cz = cur_p.get("x"), cur_p.get("z")

                # If blocked (no x/z progress), try a 1-tile perpendicular detour and step forward
                if (cx, cz) == (px, pz):
                    for det_dir in PERPENDICULAR_DETOURS[direction]:
                        st_det = _step_tile(session, det_dir)
                        dp = st_det.get("player") or {}
                        if (dp.get("x"), dp.get("z")) != (px, pz):
                            st = _step_tile(session, direction)
                            cur_p = st.get("player") or {}
                            cx, cz = cur_p.get("x"), cur_p.get("z")
                            if (cx, cz) != (dp.get("x"), dp.get("z")):
                                break

                step_idx += 1
                cur_map = st.get("map")
                cam_insp = session.inspect("camera")
                cam = extract_camera_telemetry(st, cam_insp)

                step_errors = []
                map_err = check_map_header(st)
                if map_err:
                    step_errors.append(map_err)
                cam_errs = check_camera_continuity(prev_cam, cam, outdoor=outdoor)
                step_errors.extend(cam_errs)
                prev_cam = cam

                # Determine if we should capture & scan a screenshot on this step
                landmark_hit = None
                for lm in landmarks:
                    if lm["name"] not in landmarks_captured and _match_when(lm["when"], cx, cz, cur_map):
                        landmark_hit = lm["name"]
                        break

                black_findings = []
                shot_png = None
                if landmark_hit or (scan_every > 0 and step_idx % scan_every == 0):
                    bmp_tmp = os.path.join(work_root, f"step_{step_idx:04d}.bmp")
                    session.screenshot(bmp_tmp)
                    w, h, rgb = load_rgb(bmp_tmp)
                    black_findings = detect_black_void_strips(w, h, rgb)
                    if landmark_hit:
                        shot_png = os.path.join(out_dir, f"{landmark_hit}.png")
                        save_rgb_png(shot_png, w, h, rgb)
                        landmarks_captured[landmark_hit] = shot_png
                        print(
                            f"  [SHOT] {landmark_hit}.png ({w}x{h}) at {cur_map} ({cx}, {cz})",
                            flush=True,
                        )
                    elif black_findings:
                        shot_png = os.path.join(out_dir, f"fail_step_{step_idx:04d}.png")
                        save_rgb_png(shot_png, w, h, rgb)
                    if os.path.exists(bmp_tmp):
                        os.unlink(bmp_tmp)

                for bf in black_findings:
                    step_errors.append(
                        f"black-void {bf['orientation']} strip bbox={bf['bbox']} at {cur_map} ({cx}, {cz})"
                    )

                entry = {
                    "step": step_idx,
                    "x": cx,
                    "z": cz,
                    "map": cur_map,
                    "pitch_deg": round(cam["pitch_deg"], 4) if cam else None,
                    "yaw_deg": round(cam["yaw_deg"], 4) if cam else None,
                    "roll_deg": round(cam["roll_deg"], 4) if cam else None,
                    "dist": round(cam["distance"], 4) if cam else None,
                    "fov_deg": round(cam["fov_deg"], 4) if cam else None,
                    "screenshot": shot_png,
                    "black_void_findings": black_findings,
                    "errors": step_errors,
                }
                steps_log.append(entry)
                if step_errors:
                    failures.extend(f"step {step_idx} ({cur_map} {cx},{cz}): {e}" for e in step_errors)

                # Stop conditions for this segment
                if "stop_at_z" in seg and cz is not None and cz <= seg["stop_at_z"] and direction == "UP":
                    break
                if "stop_at_x" in seg and cx is not None and cx >= seg["stop_at_x"] and direction == "RIGHT":
                    break

        report = {
            "route": route_name,
            "ok": len(failures) == 0,
            "total_steps": len(steps_log),
            "landmarks": landmarks_captured,
            "failures": failures,
            "steps": steps_log,
        }
        report_path = os.path.join(out_dir, "report.json")
        with open(report_path, "w") as f:
            json.dump(report, f, indent=2)
        print(f"[DONE] steps={len(steps_log)} failures={len(failures)} report={report_path}", flush=True)
        for fail in failures:
            print(f"  FAIL: {fail}", file=sys.stderr)
        return 0 if not failures else 1
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Synthetic Self-Test
# ---------------------------------------------------------------------------

def run_self_test():
    """Verify black-void detector, camera continuity, and map header checks."""
    w, h = 1280, 720
    # 1. Clean green/blue playfield with black 6% letterbox bars and top-left HUD box
    clean = bytearray([48, 120, 64] * (w * h))
    # Top/bottom 6% letterbox bars (should be ignored)
    for y in list(range(0, int(h * 0.06))) + list(range(int(h * 0.94), h)):
        for x in range(w):
            i = (y * w + x) * 3
            clean[i:i + 3] = b"\x00\x00\x00"
    # Top-left HUD box (x < 35%, y < 18%) (should be ignored)
    for y in range(int(h * 0.18)):
        for x in range(int(w * 0.35)):
            i = (y * w + x) * 3
            clean[i:i + 3] = b"\x01\x01\x01"

    assert detect_black_void_strips(w, h, bytes(clean)) == [], "clean image + letterbox + HUD should pass"

    # 2. Synthetic horizontal black seam strip (20% width x 6 rows in playfield interior)
    horiz = bytearray(clean)
    hx0, hx1 = 400, 700  # 301 px >= 14% of 1280 (180 px)
    hy0, hy1 = 300, 305  # 6 rows >= 4
    for y in range(hy0, hy1 + 1):
        for x in range(hx0, hx1 + 1):
            i = (y * w + x) * 3
            horiz[i:i + 3] = b"\x02\x01\x03"
    hf = detect_black_void_strips(w, h, bytes(horiz))
    assert len(hf) == 1 and hf[0]["orientation"] == "horizontal", f"expected horizontal finding, got {hf}"
    assert hf[0]["bbox"] == [hx0, hy0, hx1, hy1], f"unexpected bbox {hf[0]['bbox']}"

    # 3. Synthetic vertical black seam strip (6 cols x 25% height in playfield interior)
    vert = bytearray(clean)
    vx0, vx1 = 640, 645  # 6 cols >= 4
    vy0, vy1 = 200, 400  # 201 px >= 18% of 720 (130 px)
    for y in range(vy0, vy1 + 1):
        for x in range(vx0, vx1 + 1):
            i = (y * w + x) * 3
            vert[i:i + 3] = b"\x00\x00\x00"
    vf = detect_black_void_strips(w, h, bytes(vert))
    assert len(vf) == 1 and vf[0]["orientation"] == "vertical", f"expected vertical finding, got {vf}"
    assert vf[0]["bbox"] == [vx0, vy0, vx1, vy1], f"unexpected bbox {vf[0]['bbox']}"

    # 4. Camera continuity checks
    c0 = {"pitch_deg": -35.0, "yaw_deg": 0.0, "roll_deg": 0.0, "distance": 18.0, "fov_deg": 30.0}
    c1 = {"pitch_deg": -36.0, "yaw_deg": 2.0, "roll_deg": 0.0, "distance": 18.0, "fov_deg": 30.0}
    assert check_camera_continuity(c0, c1, outdoor=True) == []
    c_spin = {"pitch_deg": -35.0, "yaw_deg": 95.0, "roll_deg": 0.0, "distance": 18.0, "fov_deg": 30.0}
    errs = check_camera_continuity(c0, c_spin, outdoor=True)
    assert len(errs) == 2, f"expected yaw bound + step delta errors, got {errs}"
    c_pitch = {"pitch_deg": -55.0, "yaw_deg": 1.0, "roll_deg": 0.0, "distance": 18.0, "fov_deg": 30.0}
    assert len(check_camera_continuity(c0, c_pitch, outdoor=True)) == 1

    # 5. Map header check
    assert check_map_header({"map": "MAP_HEADER_VERITY_BLUFFS"}) is None
    assert check_map_header({"map": "MAP_HEADER_EVERYWHERE", "player": {"x": 64, "z": 650}}) is not None

    print("walk_inspect self-test: ALL PASSED")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Live Metal GPU seam-walk and visual defect verifier.")
    ap.add_argument("--route", default="verity_bluffs", help=f"Named route ({', '.join(sorted(ROUTES))})")
    ap.add_argument("--game", default=os.path.join(REPO, "build_macos", "main"), help="Path to headless game binary")
    ap.add_argument("--out-dir", default="/tmp/walk_inspect", help="Directory for full-res PNGs and report.json")
    ap.add_argument("--scale", type=int, default=4, help="InternalResolutionScale (default: 4)")
    ap.add_argument("--scan-every", type=int, default=1, help="Scan screenshot for black voids every N steps (default: 1)")
    ap.add_argument("--save", default=None, help="Optional save file override")
    ap.add_argument("--self-test", action="store_true", help="Run synthetic unit self-test without launching the game")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()

    return run_walk(
        game_path=args.game,
        route_name=args.route,
        out_dir=args.out_dir,
        scale=args.scale,
        scan_every=args.scan_every,
        save_path=args.save,
    )


if __name__ == "__main__":
    sys.exit(main())
