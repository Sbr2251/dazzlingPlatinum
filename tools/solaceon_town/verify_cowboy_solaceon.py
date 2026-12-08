#!/usr/bin/env python3
"""Comprehensive headless GPU walk-through & camera zone test for Cowboy Solaceon Town.

Standard library only (no Pillow/numpy). Designed to run on macOS against `build_macos/main`
with Metal GPU rendering (`SIM_RENDERER=gpu`), the 4x HD Cowboy Texture Pack (`SIM_FX_TEXPACK=1`),
and Gen 5 field camera zones (`SIM_FX_GEN5_CAMERA=1`, `ScreenLayout=wide`).

What it verifies (both Day 12:00 and Night 22:00 passes by default):
  1. Boots cleanly from a save and warps to MAP_HEADER_SOLACEON_TOWN with Gen 5 camera + texpack.
  2. Actually WALKS the player tile-by-tile across every frontier region and map seam:
       - South Route 209 seam (559,671 -> 559,668, north under the South Welcome Arch)
       - Main Street South -> Center (559,666 -> 559,656, Lost Ones #2 Vigil Lantern & PokeCenter)
       - West Corral Boardwalk (559,656 -> 557,656 -> 557,647, crossing x=558 into Zone B,
         Lost Ones #1 Corral Plaque & Day-Care Barn / Windmill)
       - North Route 210 seam (559,644 -> 559,640 -> 559,639 -> 559,640 -> 559,644, under the
         North Welcome Arch across the Route 210 South seam and back)
       - East Frontier Strip (563,658 -> 585,658, PokeCenter, Gazette, Water Tower, Moomoo Saloon
         & Stagecoach)
       - Solaceon Ruins seam (585,658 -> 593,657, smooth fade back to stock camera & untouched Ruins)
       - SW & SE Prairie Grass (552,658 and 581,663, walkable tall grass verification)
  3. At every step and waypoint, asserts:
       - Player coordinates genuinely advance (no stall/freeze/unexpected block)
       - Camera telemetry (`inspect camera`) stays active, above ground, within safe bounds,
         matches expected Zone A / Zone B / Stock Gen 5 targets, and transitions smoothly
         without popping across seams or x=558
       - Billboard health (`inspect billboards`: 0 OOB tex, 0 zero tex)
       - Screenshot black-void ratio (full-frame and top-30% sky/horizon band) stays below threshold
  4. Renders a labeled multi-panel GPU contact sheet PNG (`/tmp/cowboy_solaceon_walkthrough.png`
     by default) with live camera pitch/yaw/distance and black-ratio captions on every tile.

Usage:
    python3 tools/solaceon_town/verify_cowboy_solaceon.py [build_macos/main]
    python3 tools/solaceon_town/verify_cowboy_solaceon.py --game build_macos/main \\
        --out-dir /tmp/cowboy_solaceon_shots \\
        --contact-sheet /tmp/cowboy_solaceon_walkthrough.png
"""

import argparse
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
TEST_DIR = os.path.join(REPO_ROOT, "tools", "dazzling", "test")
if TEST_DIR not in sys.path:
    sys.path.insert(0, TEST_DIR)

import run as R  # noqa: E402

TOWN = "MAP_HEADER_SOLACEON_TOWN"
ROUTE_210_SOUTH = "MAP_HEADER_ROUTE_210_SOUTH"
DEFAULT_SAVE = os.path.join(TEST_DIR, "fixtures", "eterna_forest_grass.sav")
FALLBACK_SAVE = os.path.join(TEST_DIR, "fixtures", "fixture_field.sav")
DEFAULT_OUT_DIR = "/tmp/cowboy_solaceon_shots"
DEFAULT_CONTACT_SHEET = "/tmp/cowboy_solaceon_walkthrough.png"

RTC = {
    "day": "2026-01-02T12:00:00",
    "night": "2026-01-02T22:00:00",
}

DELTA = {
    "UP": (0, -1),
    "DOWN": (0, 1),
    "LEFT": (-1, 0),
    "RIGHT": (1, 0),
}

TITLE_STEPS = (
    [{"step": 900}]
    + [{"press": "A", "frames": 10}, {"step": 290}] * 8
    + [{"step": 600}]
)

# Expected Gen 5 camera targets for Solaceon Town (src/overlay005/field_camera.c + field_camera_zones.c)
GEN5_STOCK_PITCH = -46.5
GEN5_STOCK_DIST = 425.0
GEN5_STOCK_FOV = 13.0

ZONE_A_PITCH = -41.0     # base -46.5 + 5.5
ZONE_A_DIST = 460.0      # base 425.0 + 35.0
ZONE_A_FOV = 14.0        # base 13.0 + 1.0

ZONE_B_PITCH = -39.0     # weighted average of Zone A (+5.5) and Zone B (+9.5) -> +7.5
ZONE_B_YAW = -4.0        # weighted average of Zone A (0.0) and Zone B (-8.0) -> -4.0
ZONE_B_DIST = 460.0      # matches Zone A so crossing x=558 never dips distance

# Smoothness caps per single walked tile (Zone A fades over 4 tiles = 1.375 deg/tile,
# 8.75 dist/tile; Zone B fades over 3 tiles = max 2.0 deg/tile yaw, 1.0 deg/tile pitch).
MAX_STEP_PITCH_DELTA = 4.0
MAX_STEP_YAW_DELTA = 4.0
MAX_STEP_DIST_DELTA = 24.0


# --------------------------------------------------------------------- tiny 5x7 bitmap font (stdlib-only)
FONT_5X7 = {
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1F),
    "3": (0x1E, 0x01, 0x01, 0x0E, 0x01, 0x01, 0x1E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x06, 0x08, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
    "+": (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00),
    ":": (0x00, 0x04, 0x04, 0x00, 0x04, 0x04, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C),
    ",": (0x00, 0x00, 0x00, 0x00, 0x04, 0x04, 0x08),
    "_": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1F),
    "/": (0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10),
    "(": (0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02),
    ")": (0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08),
    "%": (0x19, 0x19, 0x02, 0x04, 0x08, 0x13, 0x13),
    "#": (0x0A, 0x1F, 0x0A, 0x0A, 0x1F, 0x0A, 0x00),
    "|": (0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "!": (0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04),
    "=": (0x00, 0x00, 0x1F, 0x00, 0x1F, 0x00, 0x00),
    "&": (0x0C, 0x12, 0x14, 0x08, 0x15, 0x12, 0x0D),
    ">": (0x10, 0x08, 0x04, 0x02, 0x04, 0x08, 0x10),
}


# --------------------------------------------------------------------- image helpers
def load_bmp(path):
    """Load an uncompressed 24/32-bit BMP into (w, h, bytearray RGB top-down)."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] != b"BM" or len(data) < 54:
        raise ValueError(f"not a valid BMP: {path}")
    off = struct.unpack_from("<I", data, 10)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    if bpp not in (24, 32) or w <= 0 or h == 0:
        raise ValueError(f"unsupported BMP ({w}x{h} {bpp}bpp): {path}")
    bottom_up = h > 0
    h = abs(h)
    bpb = bpp // 8
    stride = (w * bpb + 3) & ~3
    out = bytearray(w * h * 3)
    for y in range(h):
        sy = h - 1 - y if bottom_up else y
        row = data[off + sy * stride:off + sy * stride + w * bpb]
        o = y * w * 3
        if bpb == 3:
            out[o:o + w * 3] = row
            out[o:o + w * 3:3], out[o + 2:o + w * 3:3] = row[2::3], row[0::3]
        else:
            out[o:o + w * 3:3] = row[2::4]
            out[o + 1:o + w * 3:3] = row[1::4]
            out[o + 2:o + w * 3:3] = row[0::4]
    return w, h, out


def save_png(path, w, h, rgb):
    """Write top-down RGB bytes/bytearray as a standard PNG (stdlib only)."""
    def chunk(kind, payload):
        c = struct.pack(">I", len(payload)) + kind + payload
        return c + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)

    scanlines = bytearray()
    row_bytes = w * 3
    for y in range(h):
        scanlines.append(0)
        scanlines += rgb[y * row_bytes:(y + 1) * row_bytes]

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(scanlines), 6)))
        f.write(chunk(b"IEND", b""))


def analyze_frame_pixels(w, h, rgb, black_eps=4):
    """Compute black-void ratios (full-frame & top-30% sky band) and brightness spread."""
    total = w * h
    if total == 0:
        return {"black_ratio": 1.0, "top_black_ratio": 1.0, "mean_luma": 0.0, "luma_buckets": 0}
    top_rows = max(1, (h * 30) // 100)
    top_pixels = top_rows * w
    black = 0
    top_black = 0
    luma_sum = 0
    buckets = set()
    # Sample every pixel for exact void counts; stride-1 over bytearray is fast in CPython
    for idx in range(total):
        p = idx * 3
        r, g, b = rgb[p], rgb[p + 1], rgb[p + 2]
        if r <= black_eps and g <= black_eps and b <= black_eps:
            black += 1
            if idx < top_pixels:
                top_black += 1
        luma = (r * 3 + g * 6 + b) // 10
        luma_sum += luma
        if (idx & 15) == 0:
            buckets.add(luma >> 3)
    return {
        "black_ratio": black / total,
        "top_black_ratio": top_black / top_pixels,
        "mean_luma": luma_sum / total,
        "luma_buckets": len(buckets),
    }


def scale_rgb(w, h, rgb, nw, nh):
    """Fast box/nearest downscale from (w, h) to (nw, nh)."""
    out = bytearray(nw * nh * 3)
    xs = [min(w - 1, (x * w) // nw) * 3 for x in range(nw)]
    for y in range(nh):
        sy = min(h - 1, (y * h) // nh)
        src_row = sy * w * 3
        dst_row = y * nw * 3
        for x, sx in enumerate(xs):
            di = dst_row + x * 3
            si = src_row + sx
            out[di:di + 3] = rgb[si:si + 3]
    return nw, nh, out


def fill_rect(canvas, cw, ch, x0, y0, rw, rh, color):
    c = bytes(color)
    x1 = min(cw, x0 + rw)
    y1 = min(ch, y0 + rh)
    x0 = max(0, x0)
    y0 = max(0, y0)
    if x1 <= x0 or y1 <= y0:
        return
    span = c * (x1 - x0)
    for y in range(y0, y1):
        off = (y * cw + x0) * 3
        canvas[off:off + len(span)] = span


def draw_border(canvas, cw, ch, x0, y0, rw, rh, color, thickness=2):
    fill_rect(canvas, cw, ch, x0, y0, rw, thickness, color)
    fill_rect(canvas, cw, ch, x0, y0 + rh - thickness, rw, thickness, color)
    fill_rect(canvas, cw, ch, x0, y0, thickness, rh, color)
    fill_rect(canvas, cw, ch, x0 + rw - thickness, y0, thickness, rh, color)


def paste_rgb(canvas, cw, ch, src_w, src_h, src_rgb, ox, oy):
    for y in range(src_h):
        ty = oy + y
        if ty < 0 or ty >= ch:
            continue
        x0 = max(0, -ox)
        x1 = min(src_w, cw - ox)
        if x1 <= x0:
            continue
        dst_off = (ty * cw + ox + x0) * 3
        src_off = (y * src_w + x0) * 3
        canvas[dst_off:dst_off + (x1 - x0) * 3] = src_rgb[src_off:src_off + (x1 - x0) * 3]


def draw_text(canvas, cw, ch, x, y, text, color=(245, 245, 245), scale=1):
    """Draw crisp ASCII text using the built-in 5x7 bitmap font."""
    c = bytes(color)
    cx = x
    for ch_raw in text.upper():
        glyph = FONT_5X7.get(ch_raw, FONT_5X7[" "])
        for row_idx, bits in enumerate(glyph):
            for col_idx in range(5):
                if bits & (1 << (4 - col_idx)):
                    px = cx + col_idx * scale
                    py = y + row_idx * scale
                    for dy in range(scale):
                        ty = py + dy
                        if 0 <= ty < ch:
                            for dx in range(scale):
                                tx = px + dx
                                if 0 <= tx < cw:
                                    off = (ty * cw + tx) * 3
                                    canvas[off:off + 3] = c
        cx += 6 * scale


def build_contact_sheet(panels, out_path, title, cols=4, tile_w=420, pad=10, header_h=34, title_h=44):
    """Build a labeled multi-panel PNG contact sheet from captured panels."""
    if not panels:
        return None
    w0, h0, _ = panels[0]["image"]
    tile_h = max(120, (tile_w * h0) // max(1, w0))
    cell_w = tile_w
    cell_h = tile_h + header_h
    rows = (len(panels) + cols - 1) // cols
    sheet_w = pad + cols * (cell_w + pad)
    sheet_h = title_h + pad + rows * (cell_h + pad)

    canvas = bytearray(bytes((18, 20, 26)) * (sheet_w * sheet_h))
    # Title banner
    fill_rect(canvas, sheet_w, sheet_h, 0, 0, sheet_w, title_h, (28, 32, 42))
    fill_rect(canvas, sheet_w, sheet_h, 0, title_h - 2, sheet_w, 2, (196, 146, 72))
    draw_text(canvas, sheet_w, sheet_h, 14, 14, title, color=(250, 232, 188), scale=2)

    for i, panel in enumerate(panels):
        col = i % cols
        row = i // cols
        ox = pad + col * (cell_w + pad)
        oy = title_h + pad + row * (cell_h + pad)

        ok = panel.get("ok", True)
        bar_bg = (26, 44, 34) if ok else (78, 22, 22)
        border_col = (72, 196, 112) if ok else (235, 68, 68)
        fill_rect(canvas, sheet_w, sheet_h, ox, oy, cell_w, header_h, bar_bg)

        line1 = panel.get("line1", "")
        line2 = panel.get("line2", "")
        draw_text(canvas, sheet_w, sheet_h, ox + 6, oy + 6, line1[:66], color=(248, 248, 248), scale=1)
        draw_text(canvas, sheet_w, sheet_h, ox + 6, oy + 20, line2[:66], color=(200, 224, 210) if ok else (255, 190, 190), scale=1)

        iw, ih, irgb = panel["image"]
        sw, sh, srgb = scale_rgb(iw, ih, irgb, tile_w, tile_h)
        paste_rgb(canvas, sheet_w, sheet_h, sw, sh, srgb, ox, oy + header_h)
        draw_border(canvas, sheet_w, sheet_h, ox, oy, cell_w, cell_h, border_col, thickness=2)

    save_png(out_path, sheet_w, sheet_h, canvas)
    return out_path


# --------------------------------------------------------------------- camera telemetry
def parse_camera(cam_data):
    """Convert raw `inspect camera` JSON into human-readable degrees and world units."""
    if not cam_data or not cam_data.get("active"):
        return {"active": False}
    ang = cam_data.get("angle") or [0, 0, 0]
    raw_pitch = ang[0] - 65536 if ang[0] >= 32768 else ang[0]
    raw_yaw = ang[1] - 65536 if ang[1] >= 32768 else ang[1]
    pos_fx = cam_data.get("position_fx") or [0, 0, 0]
    tgt_fx = cam_data.get("target_fx") or [0, 0, 0]
    ppos_fx = cam_data.get("player_pos_fx") or [0, 0, 0]
    return {
        "active": True,
        "tracking": bool(cam_data.get("tracking_target")),
        "pitch_deg": raw_pitch * 360.0 / 65536.0,
        "yaw_deg": raw_yaw * 360.0 / 65536.0,
        "distance": (cam_data.get("distance") or 0) / 4096.0,
        "fov_deg": (cam_data.get("fov_y") or 0) * 360.0 / 65536.0,
        "pos": [v / 4096.0 for v in pos_fx],
        "target": [v / 4096.0 for v in tgt_fx],
        "player_pos": [v / 4096.0 for v in ppos_fx],
    }


def detect_game_binary(explicit=None):
    """Locate the native game binary (build_macos/main or build_macos_release/main)."""
    if explicit:
        p = os.path.abspath(explicit)
        if os.path.isdir(p):
            p = os.path.join(p, "main")
        if os.path.exists(p):
            return p
        raise SystemExit(f"game binary not found: {p}")
    for rel in ("build_macos/main", "build_macos_release/main", "build_linux/main"):
        p = os.path.join(REPO_ROOT, rel)
        if os.path.exists(p):
            return p
    raise SystemExit("could not locate build_macos/main or build_macos_release/main; pass --game PATH")


# --------------------------------------------------------------------- walkthrough driver
class CheckLog:
    def __init__(self):
        self.entries = []
        self.failures = []

    def check(self, cond, msg):
        status = "PASS" if cond else "FAIL"
        line = f"[{status}] {msg}"
        print(line, flush=True)
        self.entries.append({"ok": bool(cond), "msg": msg})
        if not cond:
            self.failures.append(msg)
        return bool(cond)


def where(st):
    p = st.get("player") or {}
    return st.get("map") or p.get("map"), (p.get("x"), p.get("z"))


def settle_field(client, max_frames=600):
    waited = 0
    while waited < max_frames:
        st = client.state()
        if st.get("app") == "field" and st.get("script") is None and not st.get("message_waiting"):
            if st.get("field_ready") in (True, None):
                return st
        client.cmd({"cmd": "step", "frames": 20})
        waited += 20
    return client.state()


def boot_to_field(client, save_path, log):
    r = client.cmd({"cmd": "import_save", "path": os.path.abspath(save_path)})
    log.check(bool(r.get("ok")), f"imported save {os.path.basename(save_path)}")
    for step in TITLE_STEPS:
        if "press" in step:
            client.cmd({"cmd": "press", "keys": [step["press"]], "frames": step.get("frames", 1)})
        else:
            client.cmd({"cmd": "step", "frames": step["step"]})
    # Dismiss Journal if the save opens on it
    for _ in range(120):
        st = client.state()
        if st.get("app") == "field" and st.get("player"):
            break
        client.cmd({"cmd": "press", "keys": ["B"], "frames": 10})
        client.cmd({"cmd": "step", "frames": 50})
    st = settle_field(client, 2400)
    ok = log.check(
        st.get("app") == "field" and bool(st.get("player")),
        f"booted cleanly to field ({st.get('map')} {where(st)[1]})",
    )
    if not ok:
        raise RuntimeError(f"failed to reach field: {st}")
    # Keep walkthrough unobstructed by first-visit / Arc 2 story triggers
    client.cmd({"cmd": "set_var", "name": "VAR_SOLACEON_TOWN_STATE", "value": 1})
    client.cmd({"cmd": "set_var", "name": "VAR_ARC2_PROGRESS", "value": 0})
    client.cmd({"cmd": "set_flag", "name": "FLAG_CINE_VISITED_SOLACEON", "value": True})
    return st


def warp_to(client, x, z, facing, log, mapname=TOWN, settle_frames=45):
    for _ in range(30):
        r = client.cmd({"cmd": "warp", "map": mapname, "x": x, "z": z, "dir": facing, "_expect_error": True})
        if r.get("ok"):
            break
        client.cmd({"cmd": "press", "keys": ["B"], "frames": 10})
        client.cmd({"cmd": "step", "frames": 100})
    client.cmd({"cmd": "step", "frames": 180})
    st = settle_field(client, 600)
    # Allow fade-in and camera easing to settle completely
    client.cmd({"cmd": "step", "frames": settle_frames})
    m, pos = where(st)
    log.check(m == mapname and pos == (x, z), f"warped to {mapname} ({x},{z}) -> got {m} {pos}")
    return st


def inspect_camera(client):
    r = client.cmd({"cmd": "inspect", "what": "camera"})
    return parse_camera(r.get("data"))


def inspect_billboards(client):
    r = client.cmd({"cmd": "inspect", "what": "billboards"})
    return r.get("data") or {}


def verify_camera_sanity(cam, label, log):
    if not cam.get("active"):
        return log.check(False, f"{label}: camera inactive")
    pitch = cam["pitch_deg"]
    yaw = cam["yaw_deg"]
    dist = cam["distance"]
    cam_y = cam["pos"][1]
    ply_y = cam["player_pos"][1]
    ok_bounds = (
        cam["tracking"]
        and -55.0 <= pitch <= -25.0
        and abs(yaw) <= 10.0
        and 200.0 <= dist <= 700.0
        and cam_y > ply_y + 32.0
    )
    return log.check(
        ok_bounds,
        f"{label}: camera sane (P={pitch:.2f} deg, Y={yaw:.2f} deg, D={dist:.1f}, "
        f"FOV={cam['fov_deg']:.2f}, camY={cam_y:.1f} vs plyY={ply_y:.1f}, track={cam['tracking']})",
    )


def verify_camera_target(cam, label, log, expect_pitch=None, expect_yaw=None, expect_dist=None,
                         pitch_tol=1.8, yaw_tol=1.5, dist_tol=12.0):
    errs = []
    if expect_pitch is not None and abs(cam["pitch_deg"] - expect_pitch) > pitch_tol:
        errs.append(f"pitch {cam['pitch_deg']:.2f} vs {expect_pitch:.2f}+/-{pitch_tol}")
    if expect_yaw is not None and abs(cam["yaw_deg"] - expect_yaw) > yaw_tol:
        errs.append(f"yaw {cam['yaw_deg']:.2f} vs {expect_yaw:.2f}+/-{yaw_tol}")
    if expect_dist is not None and abs(cam["distance"] - expect_dist) > dist_tol:
        errs.append(f"dist {cam['distance']:.1f} vs {expect_dist:.1f}+/-{dist_tol}")
    return log.check(
        not errs,
        f"{label}: camera target match" + (f" ({'; '.join(errs)})" if errs else
                                           f" (P={cam['pitch_deg']:.2f}, Y={cam['yaw_deg']:.2f}, D={cam['distance']:.1f})"),
    )


def walk_one_tile(client, direction, prev_cam, max_deltas, log, step_label,
                  allow_map_change=False, record_stall=True):
    """Walk exactly 1 tile via D-pad press, asserting movement and camera smoothness."""
    st0 = client.state()
    m0, (x0, z0) = where(st0)
    dx, dz = DELTA[direction]
    moved = False
    st = st0
    for attempt in range(6):
        client.cmd({"cmd": "press", "keys": [direction], "frames": 8})
        client.cmd({"cmd": "step", "frames": 14})
        st = client.state()
        m, (x, z) = where(st)
        if st.get("app") != "field":
            log.check(False, f"{step_label}: left field unexpectedly (app={st.get('app')}) walking {direction} from {(x0, z0)}")
            return st, prev_cam, False
        if (x, z) == (x0 + dx, z0 + dz) and (allow_map_change or m == m0):
            moved = True
            break
        if m != m0 and allow_map_change:
            moved = True
            break
        if (x, z) != (x0, z0):
            # Player moved by more than 1 tile (e.g. running shoes / extra step); still progressed
            moved = True
            break
        if attempt == 3:
            # Give a wandering NPC a brief window to clear the tile before failing
            client.cmd({"cmd": "step", "frames": 30})
    m1, (x1, z1) = where(st)
    if not moved:
        if record_stall:
            log.check(False, f"{step_label}: player stalled walking {direction} from {(x0, z0)} on {m0}")
        return st, prev_cam, False

    cam = inspect_camera(client)
    if cam.get("active") and prev_cam and prev_cam.get("active"):
        dp = abs(cam["pitch_deg"] - prev_cam["pitch_deg"])
        dy = abs(cam["yaw_deg"] - prev_cam["yaw_deg"])
        dd = abs(cam["distance"] - prev_cam["distance"])
        max_deltas["pitch"] = max(max_deltas["pitch"], dp)
        max_deltas["yaw"] = max(max_deltas["yaw"], dy)
        max_deltas["dist"] = max(max_deltas["dist"], dd)
        if dp > MAX_STEP_PITCH_DELTA or dy > MAX_STEP_YAW_DELTA or dd > MAX_STEP_DIST_DELTA:
            log.check(
                False,
                f"{step_label} ({x0},{z0})->({x1},{z1}): camera pop detected "
                f"(dP={dp:.2f}, dY={dy:.2f}, dD={dd:.1f})",
            )
    return st, cam, True


def walk_steps(client, direction, count, prev_cam, max_deltas, log, leg_name,
               callbacks=None, allow_map_change=False):
    """Walk `count` tiles in `direction`, invoking callbacks[pos] when reached."""
    callbacks = callbacks or {}
    st = client.state()
    cam = prev_cam
    moved_count = 0
    for i in range(count):
        st, cam, ok = walk_one_tile(
            client, direction, cam, max_deltas, log,
            f"{leg_name} step {i + 1}/{count}",
            allow_map_change=allow_map_change,
        )
        if not ok:
            break
        moved_count += 1
        _, pos = where(st)
        if pos in callbacks:
            cb_ret = callbacks[pos](st, cam)
            if isinstance(cb_ret, tuple) and len(cb_ret) == 2:
                st, cam = cb_ret
    log.check(
        moved_count == count,
        f"{leg_name}: walked {moved_count}/{count} tiles {direction} -> now at {where(st)[1]} ({where(st)[0]})",
    )
    return st, cam


def capture_waypoint(client, run_name, shot_id, title, out_dir, panels, records, log,
                     max_black_ratio, max_top_black_ratio,
                     settle_frames=36, add_to_sheet=True,
                     expect_pitch=None, expect_yaw=None, expect_dist=None):
    """Settle camera, capture GPU screenshot, check black-void/billboards/camera, record panel."""
    if settle_frames > 0:
        client.cmd({"cmd": "step", "frames": settle_frames})
    st = client.state()
    map_name, pos = where(st)
    cam = inspect_camera(client)
    bb = inspect_billboards(client)

    stem = f"{run_name}_{shot_id}"
    bmp_path = os.path.join(out_dir, f"{stem}.bmp")
    png_path = os.path.join(out_dir, f"{stem}.png")
    client.cmd({"cmd": "screenshot", "path": bmp_path})
    w, h, rgb = load_bmp(bmp_path)
    save_png(png_path, w, h, rgb)
    px = analyze_frame_pixels(w, h, rgb)

    label = f"[{run_name.upper()}] {shot_id} {title} {pos}"
    ok = True
    ok &= verify_camera_sanity(cam, label, log)
    if expect_pitch is not None or expect_yaw is not None or expect_dist is not None:
        ok &= verify_camera_target(
            cam, label, log,
            expect_pitch=expect_pitch, expect_yaw=expect_yaw, expect_dist=expect_dist,
        )
    ok &= log.check(
        px["black_ratio"] <= max_black_ratio and px["top_black_ratio"] <= max_top_black_ratio and px["luma_buckets"] >= 4,
        f"{label}: pixels clean (black={px['black_ratio']:.2%}, top_black={px['top_black_ratio']:.2%}, "
        f"mean_luma={px['mean_luma']:.1f}, buckets={px['luma_buckets']})",
    )
    ok &= log.check(
        bb.get("oob_count", 0) == 0 and bb.get("zero_tex_count", 0) == 0,
        f"{label}: billboards healthy (drawn={bb.get('drawn')}, oob={bb.get('oob_count')}, zero_tex={bb.get('zero_tex_count')})",
    )

    rec = {
        "run": run_name,
        "id": shot_id,
        "title": title,
        "map": map_name,
        "pos": list(pos),
        "ok": ok,
        "png": png_path,
        "camera": cam,
        "pixels": px,
        "billboards": {
            "drawn": bb.get("drawn"),
            "oob_count": bb.get("oob_count"),
            "zero_tex_count": bb.get("zero_tex_count"),
        },
    }
    records.append(rec)

    if add_to_sheet:
        p_str = f"{cam['pitch_deg']:.1f}" if cam.get("active") else "?"
        y_str = f"{cam['yaw_deg']:.1f}" if cam.get("active") else "?"
        d_str = f"{cam['distance']:.0f}" if cam.get("active") else "?"
        panels.append({
            "ok": ok,
            "image": (w, h, rgb),
            "line1": f"{run_name.upper()} {shot_id[:2]} {title} ({pos[0]},{pos[1]})",
            "line2": f"P:{p_str} Y:{y_str} D:{d_str} BLK:{px['black_ratio']*100:.1f}% {'OK' if ok else 'FAIL'}",
        })
    return st, cam


def verify_prairie_walkable(client, origin_x, origin_z, name, prev_cam, max_deltas, log):
    """Verify the player can take a real walk step inside a prairie grass patch and step back."""
    opposite = {"UP": "DOWN", "DOWN": "UP", "LEFT": "RIGHT", "RIGHT": "LEFT"}
    for direction in ("RIGHT", "LEFT", "DOWN", "UP"):
        dx, dz = DELTA[direction]
        client.cmd({"cmd": "press", "keys": [direction], "frames": 8})
        client.cmd({"cmd": "step", "frames": 14})
        st = client.state()
        _, pos = where(st)
        if pos == (origin_x + dx, origin_z + dz):
            cam1 = inspect_camera(client)
            st2, cam2, ok_back = walk_one_tile(
                client, opposite[direction], cam1, max_deltas, log, f"{name} return",
            )
            log.check(
                ok_back and where(st2)[1] == (origin_x, origin_z),
                f"{name}: walkable tall grass verified ({(origin_x, origin_z)} -> {pos} -> {where(st2)[1]})",
            )
            return st2, cam2
    log.check(False, f"{name}: could not walk any direction from prairie tile {(origin_x, origin_z)}")
    return client.state(), prev_cam


def run_pass(game_path, save_path, out_dir, tod, renderer, scale, layout,
             max_black_ratio, max_top_black_ratio, keep_run_dir, panels, records, log):
    print(f"\n=== Cowboy Solaceon GPU Walk-Through ({tod.upper()} | RTC={RTC[tod]} | renderer={renderer}) ===", flush=True)
    work_root = tempfile.mkdtemp(prefix=f"dz-cowboy-{tod}-")
    eff_layout = layout
    if renderer == "gl" and eff_layout == "wide":
        print("note: ScreenLayout=wide requires gpu backend; using vertical for gl", flush=True)
        eff_layout = "vertical"

    env_extra = {
        "SIM_RENDERER": renderer,
        "SIM_FX_TEXPACK": "1",
        "SIM_FX_GEN5_CAMERA": "1",
        "SIM_HEADLESS_INTERACTIVE_FX": "1",
        "SIM_FX_CINE": "0",
        "SIM_FIXED_RTC": RTC[tod],
    }
    config_extra = {
        "ScreenLayout": eff_layout,
        "InternalResolutionScale": str(scale),
    }
    # Write [General] Gen 5 camera + 5x5 streaming AND [Cheats] DisableRandomEncounters
    # so prairie-grass walk verification is never interrupted by a random wild battle.
    prj_extra = {
        "Gen5FieldCamera": "true",
        "FieldLoadRadius": "5",
        "OverworldCinematics": "false\n\n[Cheats]\nDisableRandomEncounters=true",
    }

    max_deltas = {"pitch": 0.0, "yaw": 0.0, "dist": 0.0}
    client = None
    try:
        client = R.GameClient(
            game_path,
            work_root,
            f"cowboy_{tod}",
            env_extra=env_extra,
            config_extra=config_extra,
            prj_extra=prj_extra,
        )
        boot_to_field(client, save_path, log)

        # ------------------------------------------------------------------
        # 1. South Route 209 seam (559,671 -> 559,668, north under South Welcome Arch)
        # ------------------------------------------------------------------
        warp_to(client, 559, 671, "DIR_NORTH", log)
        _, cam = capture_waypoint(
            client, tod, "01_south_seam", "SOUTH R209 SEAM", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=GEN5_STOCK_PITCH, expect_yaw=0.0, expect_dist=GEN5_STOCK_DIST,
        )
        _, cam = walk_steps(client, "UP", 3, cam, max_deltas, log, f"[{tod}] south_arch_walk")
        _, cam = capture_waypoint(
            client, tod, "02_south_arch", "UNDER SOUTH ARCH", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
        )

        # ------------------------------------------------------------------
        # 2. Main Street South -> Center (559,668 -> 559,666 -> 559,656)
        # ------------------------------------------------------------------
        _, cam = walk_steps(client, "UP", 2, cam, max_deltas, log, f"[{tod}] main_st_approach")
        _, cam = walk_steps(
            client, "UP", 10, cam, max_deltas, log, f"[{tod}] main_st_south_to_center",
            callbacks={
                (559, 662): lambda _st, _cam: capture_waypoint(
                    client, tod, "03_main_st_south", "MAIN ST VIGIL #2", out_dir, panels, records, log,
                    max_black_ratio, max_top_black_ratio, settle_frames=24,
                    expect_pitch=ZONE_A_PITCH, expect_yaw=0.0, expect_dist=ZONE_A_DIST,
                ),
            },
        )
        _, cam = capture_waypoint(
            client, tod, "04_main_st_center", "MAIN ST CENTER", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=ZONE_A_PITCH, expect_yaw=0.0, expect_dist=ZONE_A_DIST,
        )

        # ------------------------------------------------------------------
        # 3. West Corral Boardwalk (559,656 -> 557,656 -> 557,647)
        #    Explicitly walks across x=558 into Zone B and verifies no zoom dip!
        # ------------------------------------------------------------------
        _, cam = walk_steps(client, "LEFT", 2, cam, max_deltas, log, f"[{tod}] cross_x558_to_boardwalk")
        _, cam = capture_waypoint(
            client, tod, "04b_corral_entry", "CORRAL X557 ENTRY", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio, add_to_sheet=False,
            expect_pitch=ZONE_B_PITCH, expect_yaw=ZONE_B_YAW, expect_dist=ZONE_B_DIST,
        )
        _, cam = walk_steps(
            client, "UP", 9, cam, max_deltas, log, f"[{tod}] west_corral_boardwalk",
            callbacks={
                (557, 652): lambda _st, _cam: capture_waypoint(
                    client, tod, "05_corral_plaque", "CORRAL BOARDWALK", out_dir, panels, records, log,
                    max_black_ratio, max_top_black_ratio, settle_frames=24,
                    expect_pitch=ZONE_B_PITCH, expect_yaw=ZONE_B_YAW, expect_dist=ZONE_B_DIST,
                ),
            },
        )
        _, cam = capture_waypoint(
            client, tod, "06_corral_barn", "BARN & WINDMILL", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_dist=ZONE_A_DIST,
        )

        # ------------------------------------------------------------------
        # 4. North Route 210 seam (559,644 -> 559,640 -> 559,639 -> 559,640 -> 559,644)
        # ------------------------------------------------------------------
        warp_to(client, 559, 644, "DIR_NORTH", log)
        _, cam = capture_waypoint(
            client, tod, "07_north_arch_in", "NORTH ARCH APPROACH", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=ZONE_A_PITCH, expect_yaw=0.0, expect_dist=ZONE_A_DIST,
        )
        _, cam = walk_steps(client, "UP", 4, cam, max_deltas, log, f"[{tod}] north_arch_out")
        _, cam = capture_waypoint(
            client, tod, "08_north_seam", "NORTH R210 SEAM", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=GEN5_STOCK_PITCH, expect_yaw=0.0, expect_dist=GEN5_STOCK_DIST,
        )
        # Cross 1 tile into Route 210 South and immediately step back to verify 0 pop across map header change
        st_r210, cam = walk_steps(
            client, "UP", 1, cam, max_deltas, log, f"[{tod}] cross_into_r210", allow_map_change=True,
        )
        log.check(
            where(st_r210)[0] == ROUTE_210_SOUTH,
            f"[{tod}] crossed north seam into {ROUTE_210_SOUTH} (got {where(st_r210)})",
        )
        st_back, cam = walk_steps(
            client, "DOWN", 1, cam, max_deltas, log, f"[{tod}] cross_back_to_solaceon", allow_map_change=True,
        )
        log.check(
            where(st_back)[0] == TOWN and where(st_back)[1] == (559, 640),
            f"[{tod}] crossed back into {TOWN} (559,640) (got {where(st_back)})",
        )
        _, cam = walk_steps(client, "DOWN", 4, cam, max_deltas, log, f"[{tod}] north_arch_return")
        _, cam = capture_waypoint(
            client, tod, "09_north_return", "NORTH ARCH RETURN", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=ZONE_A_PITCH, expect_yaw=0.0, expect_dist=ZONE_A_DIST,
        )

        # ------------------------------------------------------------------
        # 5. East Frontier Strip (563,658 -> 585,658)
        # ------------------------------------------------------------------
        warp_to(client, 563, 658, "DIR_EAST", log)
        _, cam = capture_waypoint(
            client, tod, "10_east_start", "EAST STRIP POKECTR", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=ZONE_A_PITCH, expect_yaw=0.0, expect_dist=ZONE_A_DIST,
        )
        _, cam = walk_steps(
            client, "RIGHT", 22, cam, max_deltas, log, f"[{tod}] east_frontier_strip",
            callbacks={
                (574, 658): lambda _st, _cam: capture_waypoint(
                    client, tod, "11_east_mid", "GAZETTE & WTR TOWER", out_dir, panels, records, log,
                    max_black_ratio, max_top_black_ratio, settle_frames=20,
                    expect_pitch=ZONE_A_PITCH, expect_yaw=0.0, expect_dist=ZONE_A_DIST,
                ),
            },
        )
        _, cam = capture_waypoint(
            client, tod, "12_saloon_east", "SALOON & STAGECOACH", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=ZONE_A_PITCH, expect_yaw=0.0, expect_dist=ZONE_A_DIST,
        )

        # ------------------------------------------------------------------
        # 6. Solaceon Ruins Seam (585,658 -> 593,657)
        #    Walks across the 4-tile fade (x=585..589) into untouched Ruins (x>=590)
        # ------------------------------------------------------------------
        _, cam = walk_steps(client, "RIGHT", 3, cam, max_deltas, log, f"[{tod}] ruins_fade_approach")
        _, cam = capture_waypoint(
            client, tod, "13_ruins_fade", "RUINS CAMERA FADE", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio, settle_frames=24,
        )
        # Walk from (588,658) to (593,657): try RIGHT x5 + UP x1, or UP x1 earlier if z=658 is fenced near x=592
        cur_st = client.state()
        for step_i in range(5):
            _, (cx, cz) = where(cur_st)
            st_try, cam_try, ok_r = walk_one_tile(
                client, "RIGHT", cam, max_deltas, log, f"[{tod}] ruins_seam_right {step_i + 1}/5",
                record_stall=(cz != 658),
            )
            if ok_r:
                cur_st, cam = st_try, cam_try
            elif cz == 658:
                # Step north onto z=657 and continue east
                cur_st, cam, ok_u = walk_one_tile(client, "UP", cam, max_deltas, log, f"[{tod}] ruins_seam_step_up")
                if ok_u:
                    cur_st, cam, _ = walk_one_tile(client, "RIGHT", cam, max_deltas, log, f"[{tod}] ruins_seam_right_alt")
            else:
                break
        if where(cur_st)[1][1] == 658:
            cur_st, cam, _ = walk_one_tile(client, "UP", cam, max_deltas, log, f"[{tod}] ruins_seam_final_up")
        log.check(
            where(cur_st)[1] == (593, 657),
            f"[{tod}] ruins_seam: reached Solaceon Ruins (593,657) -> got {where(cur_st)[1]}",
        )
        _, cam = capture_waypoint(
            client, tod, "14_ruins_seam", "RUINS STOCK CAMERA", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
            expect_pitch=GEN5_STOCK_PITCH, expect_yaw=0.0, expect_dist=GEN5_STOCK_DIST,
        )

        # ------------------------------------------------------------------
        # 7. SW & SE Prairie Grass (552,658 and 581,663)
        # ------------------------------------------------------------------
        warp_to(client, 552, 658, "DIR_SOUTH", log)
        _, cam = capture_waypoint(
            client, tod, "15_prairie_sw", "SW PRAIRIE GRASS", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
        )
        verify_prairie_walkable(client, 552, 658, f"[{tod}] SW prairie grass", cam, max_deltas, log)

        warp_to(client, 581, 663, "DIR_SOUTH", log)
        _, cam = capture_waypoint(
            client, tod, "16_prairie_se", "SE PRAIRIE GRASS", out_dir, panels, records, log,
            max_black_ratio, max_top_black_ratio,
        )
        verify_prairie_walkable(client, 581, 663, f"[{tod}] SE prairie grass", cam, max_deltas, log)

        print(
            f"  [{tod.upper()}] max per-tile camera delta: "
            f"dPitch={max_deltas['pitch']:.2f} deg, dYaw={max_deltas['yaw']:.2f} deg, dDist={max_deltas['dist']:.1f}",
            flush=True,
        )
    except Exception as exc:
        log.check(False, f"[{tod.upper()}] unhandled error: {exc}")
        if client is not None:
            try:
                fail_bmp = os.path.join(out_dir, f"{tod}_failure.bmp")
                client.cmd({"cmd": "screenshot", "path": fail_bmp}, timeout=10)
            except Exception:
                pass
    finally:
        if client is not None:
            try:
                stderr_dst = os.path.join(out_dir, f"game_{tod}.stderr.log")
                client.close()
                if os.path.exists(client.stderr_path):
                    shutil.copy(client.stderr_path, stderr_dst)
            except Exception:
                pass
        if not keep_run_dir:
            shutil.rmtree(work_root, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("game_pos", nargs="?", default=None, help="Optional path to build_macos or build_macos/main")
    ap.add_argument("--game", default=None, help="Path to game binary (default: auto-detect build_macos/main)")
    ap.add_argument("--save", default=None, help="Raw .sav/.dsv to import (default: eterna_forest_grass.sav)")
    ap.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help=f"Screenshot/log directory (default: {DEFAULT_OUT_DIR})")
    ap.add_argument("--contact-sheet", default=DEFAULT_CONTACT_SHEET,
                    help=f"Output labeled PNG contact sheet path (default: {DEFAULT_CONTACT_SHEET})")
    ap.add_argument("--only", choices=("day", "night"), default=None, help="Run only day or night pass (default: both)")
    ap.add_argument("--renderer", choices=("gpu", "gl"), default="gpu", help="Render backend (default: gpu)")
    ap.add_argument("--scale", type=int, default=2, help="InternalResolutionScale (default: 2)")
    ap.add_argument("--layout", choices=("wide", "vertical", "horizontal"), default="wide",
                    help="ScreenLayout (default: wide)")
    ap.add_argument("--max-black-ratio", type=float, default=0.15,
                    help="Max allowed near-pure-black pixel fraction per frame (default: 0.15)")
    ap.add_argument("--max-top-black-ratio", type=float, default=0.20,
                    help="Max allowed near-pure-black pixel fraction in top 30%% sky band (default: 0.20)")
    ap.add_argument("--keep-run-dir", action="store_true", help="Keep temporary symlinked run dirs")
    args = ap.parse_args()

    game_path = detect_game_binary(args.game or args.game_pos)
    save_path = args.save or (DEFAULT_SAVE if os.path.exists(DEFAULT_SAVE) else FALLBACK_SAVE)
    if not os.path.exists(save_path):
        raise SystemExit(f"save fixture not found: {save_path}")

    os.makedirs(args.out_dir, exist_ok=True)
    passes = [args.only] if args.only else ["day", "night"]
    log = CheckLog()
    panels = []
    records = []
    t0 = time.monotonic()

    for tod in passes:
        run_pass(
            game_path=game_path,
            save_path=save_path,
            out_dir=args.out_dir,
            tod=tod,
            renderer=args.renderer,
            scale=args.scale,
            layout=args.layout,
            max_black_ratio=args.max_black_ratio,
            max_top_black_ratio=args.max_top_black_ratio,
            keep_run_dir=args.keep_run_dir,
            panels=panels,
            records=records,
            log=log,
        )

    passed = sum(1 for e in log.entries if e["ok"])
    total = len(log.entries)
    failed = len(log.failures)
    elapsed = time.monotonic() - t0

    sheet_title = (
        f"COWBOY SOLACEON GPU WALKTHROUGH ({'+'.join(p.upper() for p in passes)}) "
        f"| {passed}/{total} PASS | {args.renderer.upper()} TEXPACK=1"
    )
    sheet_path = None
    if panels:
        sheet_path = build_contact_sheet(panels, args.contact_sheet, sheet_title, cols=4, tile_w=420)

    report = {
        "ok": failed == 0,
        "elapsed_sec": round(elapsed, 2),
        "game": game_path,
        "renderer": args.renderer,
        "texpack": True,
        "layout": args.layout,
        "passes": passes,
        "checks_passed": passed,
        "checks_total": total,
        "failures": log.failures,
        "contact_sheet": sheet_path,
        "waypoints": records,
    }
    report_path = os.path.join(args.out_dir, "report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(
        f"\n{'PASS' if failed == 0 else 'FAIL'}: {passed}/{total} checks passed in {elapsed:.1f}s\n"
        f"  Report:        {report_path}\n"
        f"  Contact sheet: {sheet_path or '(none)'}",
        flush=True,
    )
    if log.failures:
        print("Failures:", flush=True)
        for msg in log.failures:
            print(f"  - {msg}", flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
