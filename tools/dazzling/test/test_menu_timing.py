#!/usr/bin/env python3
"""Lockstep probes for menu opening time, Party taps and Poketch shutdown.

The scenario runner steps in chunks for its waits, so it cannot say which
rendered frame first accepts a key. This script drives the same lockstep
protocol one frame at a time and reports offsets from the frame that sampled
the start-menu A press. Live heap names show when the field, the Poketch and
the child app exist, and a one-frame B press at each offset shows whether the
child reads input yet: a press during a fade is lost, because pressedKeys
lives for one frame.

The in-repo fixture has not obtained the Poketch, so watch cases use a copy
with the Poketch block enabled and its app registered. The block is found by
its default map markers rather than a fixed save offset, and both save copies
get a fresh CRC.

Examples:
  python3 tools/dazzling/test/test_menu_timing.py timing --expect-bag 24 --expect-party 24
  python3 tools/dazzling/test/test_menu_timing.py timing --layout vertical
  python3 tools/dazzling/test/test_menu_timing.py timing --seq /tmp/menu-frames
"""
import argparse
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
os.environ.setdefault("SDL_VIDEO_DRIVER", "offscreen")
import run as R  # noqa: E402

MARKERS = bytes([104, 152, 120, 152, 136, 152, 152, 152, 168, 152, 184, 152])
APPS = {"digital": 0, "counter": 10, "analog": 11, "dot": 17}
GENERAL_SIZE = 0xCF2C
TRACKED = ("FIELD1", "POKETCH_MAIN", "POKETCH_APP", "BAG", "PARTY_MENU")


def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def poketch_offset(data, base):
    """Offset of the Poketch block, or None when this copy has no block."""
    j = data.find(MARKERS, base, base + GENERAL_SIZE)
    if j < 0:
        return None
    # The markers sit 169 bytes into struct Poketch (include/poketch.h).
    p = j - 169
    if data[p + 3] != 1:  # the digital watch is registered at init
        raise ValueError(f"unexpected Poketch block at {p:#x}: {bytes(data[p:p + 8])!r}")
    return p


def make_save(out, app="digital", src=None, dot=None, party_count=None):
    src = src or os.path.join(HERE, "fixtures", "fixture_field.sav")
    data = bytearray(open(src, "rb").read())
    for base in (0, 0x40000):
        p = poketch_offset(data, base)
        if p is None:
            continue
        if app is None:
            data[p] &= ~1
        else:
            data[p] |= 1  # poketchEnabled
            for a in APPS.values():
                data[p + 3 + a] = 1
            data[p + 1] = len(APPS)  # appCount
            data[p + 2] = APPS[app]  # appIndex
        if dot is not None:
            data[p] |= 4  # dotArtModifiedByPlayer
            data[p + 42:p + 42 + 120] = dot
        if party_count is not None:
            for off in range(base, base + 0x400, 4):
                cap, count = struct.unpack_from("<ii", data, off)
                if cap == 6 and 1 <= count <= 6:
                    struct.pack_into("<i", data, off + 4, party_count)
                    break
        foot = base + GENERAL_SIZE - 20
        struct.pack_into("<H", data, foot + 18, crc16(data[base:foot]))
    with open(out, "wb") as f:
        f.write(data)
    return out


class Session:
    def __init__(self, name, game, save, layout="wide", env=None, config=None,
                 prj=None, work_root=None):
        cfg = {"InternalResolutionScale": "1"}
        if layout:
            cfg["ScreenLayout"] = layout
        cfg.update(config or {})
        e = {"SIM_RENDERER": "gpu", "SIM_FX_WIDEBAG": "1", "SIM_WIDE_DEBUG": "1"}
        e.update(env or {})
        work_root = work_root or tempfile.mkdtemp(prefix="dz-menu-")
        os.makedirs(work_root, exist_ok=True)
        self.c = R.GameClient(game, work_root, name, env_extra=e,
                              config_extra=cfg, prj_extra=prj)
        self.save = save

    def cmd(self, obj):
        return self.c.cmd(obj)

    def step(self, n=1):
        return self.cmd({"cmd": "step", "frames": n})["frame"] if n else self.state()["frame"]

    def press(self, keys, n=1):
        if isinstance(keys, str):
            keys = [keys]
        return self.cmd({"cmd": "press", "keys": keys, "frames": n})["frame"]

    def state(self):
        return self.c.state()

    def heaps(self):
        r = self.cmd({"cmd": "memory"})
        return {h["name"]: h for h in r["memory"]["heaps"] if h["size"]}

    def shot(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        bmp = path if path.endswith(".bmp") else path + ".bmp"
        self.cmd({"cmd": "screenshot", "path": bmp})
        if path.endswith(".png"):
            w, h, rgb = R.load_image(bmp)
            R.save_png(path, w, h, rgb)
            os.unlink(bmp)
        return path

    def boot(self, settle=240):
        self.cmd({"cmd": "import_save", "path": os.path.abspath(self.save)})
        self.step(900)
        for _ in range(30):
            if self.state().get("app") == "field":
                break
            self.press("A", 10)
            self.step(300)
        assert self.state().get("app") == "field", self.state()
        self.step(settle)
        return self

    def open_menu(self, downs=0):
        self.press("X", 10)
        self.step(120)
        for _ in range(downs):
            self.press("DOWN", 10)
            self.step(60)

    def close(self):
        self.c.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def trace_opening(s, app, seq=""):
    """Heap ownership at each offset from the A press, with optional frames."""
    out = []
    s.press("A", 1)
    for i in range(46):
        out.append([i, sorted(k for k in s.heaps() if k in TRACKED)])
        if seq:
            s.shot(os.path.join(seq, app, f"{i:02d}.png"))
        if i < 45:
            s.step(1)
    return out


def close_child(s, heap):
    s.press("B", 1)
    s.step(45)
    assert heap not in s.heaps(), (heap, sorted(k for k in s.heaps() if k))


def first_input(s, heap, lo=8, hi=40):
    """A one-frame B at every offset; True means the child acted on it.

    The start menu keeps its cursor on the same entry after a child returns,
    so each offset gets a fresh opening in the same session.
    """
    vals = {}
    for d in range(lo, hi + 1):
        s.press("A", 1)
        s.step(d - 1)
        s.press("B", 1)
        s.step(18)
        ok = heap not in s.heaps()
        vals[d] = ok
        if not ok:
            s.step(40)  # let the opening finish before closing it for real
            s.press("B", 1)
        s.step(45)
        assert heap not in s.heaps(), ("return", heap, d, sorted(k for k in s.heaps() if k))
    return vals


def run_timing(args):
    tmp = tempfile.mkdtemp(prefix="dz-menu-save-")
    save = make_save(os.path.join(tmp, "save.sav"), "digital" if args.watch else None,
                     src=args.save)
    res = {"watch": bool(args.watch), "layout": args.layout,
           "widebag": args.widebag, "fast": args.fast}
    with Session("timing", args.game, save, layout=args.layout,
                 env={"SIM_FX_WIDEBAG": args.widebag, "SIM_G2_GPU": args.g2},
                 prj={"FieldFastRebuild": args.fast},
                 work_root=args.work_root) as s:
        s.boot()
        res["perf"] = s.cmd({"cmd": "perf"})["perf"]
        s.open_menu()
        cur = None
        for app in args.apps.split(","):
            if app == "bag":
                downs = 3 if cur is None else 1 if cur == "party" else 0
                for _ in range(downs):
                    s.press("DOWN", 10); s.step(60)
                heap = "BAG"
            else:
                if cur is None:
                    for _ in range(2):
                        s.press("DOWN", 10); s.step(60)
                elif cur == "bag":
                    s.press("UP", 10); s.step(60)
                heap = "PARTY_MENU"
            res[app + "_trace"] = trace_opening(s, app, args.seq)
            if args.panel:
                s.cmd({"cmd": "panel", "open": True}); s.step(10)
                if args.seq:
                    s.shot(os.path.join(args.seq, app, "panel.png"))
                s.cmd({"cmd": "panel", "open": False}); s.step(10)
            close_child(s, heap)
            vals = first_input(s, heap, args.lo, args.hi)
            res[app + "_first_b"] = vals
            first = min((d for d, v in vals.items() if v), default=None)
            res[app + "_first_input"] = first
            # A lost press after an accepted one would mean input came and went.
            assert first is not None and all(vals[d] for d in vals if d >= first), (app, vals)
            print(f"{app}: child heap at "
                  f"{min(i for i, h in res[app + '_trace'] if heap in h)}, "
                  f"Poketch heaps gone at "
                  f"{min((i for i, h in res[app + '_trace'] if 'POKETCH_MAIN' not in h), default=None)}, "
                  f"first B accepted at +{first}", flush=True)
            expect = getattr(args, "expect_" + app)
            if expect is not None:
                assert first == expect, f"{app} first input +{first}, expected +{expect}"
            cur = app
    if args.out:
        with open(args.out, "w") as f:
            json.dump(res, f, indent=1)
    return res


# --- Party taps -------------------------------------------------------------
PANELS = [(0, 0), (128, 8), (0, 48), (128, 56), (0, 96), (128, 104)]
CENTERS = [(x + 64, y + 24) for x, y in PANELS]


def view_rect(w, h):
    """The wide 16:9 view inside a window, as the simulator letterboxes it."""
    vw, vh = w, int(w / (16 / 9))
    vx, vy = 0, (h - vh) // 2
    if vh > h:
        vh, vw = h, int(h * 16 / 9)
        vx, vy = (w - vw) // 2, 0
    return vx, vy, vw, vh


def main_rect(w, h):
    vx, vy, vw, vh = view_rect(w, h)
    return vx + int(0.125 * vw), vy, int(0.75 * vw), vh


def finger_at(s, x, y, w=1024, h=576, frames=3, settle=10):
    """A normalized finger on a logical main-screen pixel.

    This goes through the simulator's real finger routing, including the
    virtual controls, the panel handles and the sub-screen panel, rather
    than the DS touch command.
    """
    mx, my, mw, mh = main_rect(w, h)
    nx = (mx + (x + 0.5) / 255 * mw) / w
    ny = (my + (y + 0.5) / 191 * mh) / h
    s.cmd({"cmd": "finger", "x": nx, "y": ny, "frames": frames})
    if settle:
        s.step(settle)
    return nx, ny


def finger_px(s, px, py, w=1024, h=576, frames=3):
    """A finger on an actual window pixel, for boundary cases."""
    s.cmd({"cmd": "finger", "x": px / w, "y": py / h, "frames": frames})
    s.step(10)


def first_tap_frame(s, slot, w, h, limit=120):
    """Offset of the first one-frame tap the list accepts, probing each frame.

    A tap while main touch is off queues nothing, so probing can't disturb
    the frame it's looking for.
    """
    before = len(tap_log(s))
    for d in range(1, limit + 1):
        finger_at(s, *CENTERS[slot], w, h, frames=1, settle=0)
        if len(tap_log(s)) > before:
            return d
    raise AssertionError(f"no tap accepted within {limit} frames")


def tap_log(s):
    with open(s.c.stderr_path, encoding="utf-8", errors="replace") as f:
        return [l for l in f.read().splitlines() if "[wideparty]" in l]


def cursor_slot(s, w=1024, h=576, shot=""):
    """Which member the orange cursor frame is on, read from the screenshot."""
    path = shot or os.path.join(tempfile.mkdtemp(prefix="dz-cursor-"), "party.bmp")
    s.shot(path if path.endswith(".bmp") else path + ".bmp")
    img = path if path.endswith(".bmp") else path + ".bmp"
    iw, ih, rgb = R.load_image(img)
    if shot and shot.endswith(".png"):
        R.save_png(shot, iw, ih, rgb)
    mx, my, mw, mh = main_rect(w, h)
    counts = []
    for left, top in PANELS:
        x0, x1 = mx + left * mw // 256, mx + (left + 128) * mw // 256
        y0, y1 = my + top * mh // 192, my + (top + 48) * mh // 192
        n = 0
        for yy in range(max(0, y0 - 4), min(ih, y1 + 4)):
            for xx in range(max(0, x0 - 4), min(iw, x1 + 4)):
                i = (yy * iw + xx) * 3
                r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
                if r >= 220 and 50 <= g <= 180 and b <= 90 and r - g >= 60:
                    n += 1
        counts.append(n)
    slot = max(range(6), key=lambda i: counts[i])
    assert counts[slot] > 300 and counts[slot] > 3 * sorted(counts)[-2], counts
    return slot


def expect_cursor(s, want, label, w=1024, h=576, shot=""):
    got = cursor_slot(s, w, h, shot)
    print(f"  {label}: cursor {got}", flush=True)
    assert got == want, f"{label}: cursor {got}, expected {want}"


def add_members(s):
    for slot, sp in [(3, "SPECIES_GEODUDE"), (4, "SPECIES_MACHOP"), (5, "SPECIES_BIDOOF")]:
        s.cmd({"cmd": "set_party", "slot": slot, "species": sp, "level": 12})


def open_party(s):
    s.open_menu(2)
    s.press("A", 1)
    s.step(60)
    assert "PARTY_MENU" in s.heaps()


def run_party_tap(args):
    tmp = tempfile.mkdtemp(prefix="dz-menu-save-")
    out = args.seq
    def shot(name):
        return os.path.join(out, name + ".png") if out else ""
    if args.case == "phone":
        w, h = 1300, 600
    else:
        w, h = 1024, 576
    count = 1 if args.case == "small" else None
    save = make_save(os.path.join(tmp, "save.sav"), "digital", party_count=count)
    config = {"WindowWidth": str(w), "WindowHeight": str(h)} if args.case == "phone" else None
    env = {"SIM_G2_GPU": args.g2}
    if args.case == "phone":
        env["SIM_TOUCHPAD"] = "1"  # the virtual controls a phone shows
    layout = "vertical" if args.case == "dual" else "wide"
    with Session("tap", args.game, save, layout=layout, env=env, config=config,
                 prj={"FieldFastRebuild": "true"}, work_root=args.work_root) as s:
        s.boot()
        perf = s.cmd({"cmd": "perf"})["perf"]
        print(f"case {args.case}: window {w}x{h} wide={perf['wide']} "
              f"renderer={perf['renderer']} g2_gpu={perf['g2_gpu']}", flush=True)
        if args.case in ("six", "phone", "unsupported"):
            add_members(s)
        if args.case == "unsupported":
            for it, q in [("ITEM_POTION", 3), ("ITEM_TM01", 1)]:
                s.cmd({"cmd": "give_item", "item": it, "qty": q})
            # Potion: Bag -> medicine pocket -> USE, which opens Party in an
            # item-use mode. A member tap there must do nothing.
            s.open_menu(3); s.press("A", 1); s.step(60)
            s.press("RIGHT", 10); s.step(60)
            s.press("A", 10); s.step(60)
            if out: s.shot(shot("potion-menu"))
            s.press("A", 10); s.step(120)
            assert "PARTY_MENU" in s.heaps(), sorted(k for k in s.heaps() if k)
            if out: s.shot(shot("potion-party"))
            before = len(tap_log(s))
            finger_at(s, *CENTERS[5], w, h)
            assert len(tap_log(s)) == before, tap_log(s)
            expect_cursor(s, 0, "item-use tap ignored", w, h, shot("potion-tap"))
            s.press("B", 1); s.step(120)
            assert "BAG" in s.heaps(), sorted(k for k in s.heaps() if k)
            # Teach: two more pockets to TM01, then USE.
            s.press("RIGHT", 10); s.step(60); s.press("RIGHT", 10); s.step(60)
            s.press("A", 10); s.step(60)
            if out: s.shot(shot("tm-menu"))
            for _ in range(6):
                s.press("A", 10); s.step(120)
                if "PARTY_MENU" in s.heaps():
                    break
            if out: s.shot(shot("tm-party"))
            assert "PARTY_MENU" in s.heaps(), sorted(k for k in s.heaps() if k)
            before = len(tap_log(s))
            finger_at(s, *CENTERS[5], w, h)
            assert len(tap_log(s)) == before, tap_log(s)
            expect_cursor(s, 0, "teach tap ignored", w, h, shot("tm-tap"))
            return
        open_party(s)
        if args.case == "dual":
            before = len(tap_log(s))
            # The main screen is the top half here; tap its second member.
            s.cmd({"cmd": "finger", "x": 0.75, "y": 0.08, "frames": 3}); s.step(10)
            assert len(tap_log(s)) == before, tap_log(s)
            if out: s.shot(shot("dual"))
            return
        if args.case == "small":
            expect_cursor(s, 0, "one member", w, h, shot("one"))
            finger_at(s, *CENTERS[1], w, h)
            finger_at(s, *CENTERS[5], w, h)
            finger_at(s, 128, 180, w, h)
            expect_cursor(s, 0, "empty slots and margin", w, h, shot("one-empty"))
            return
        expect_cursor(s, 0, "no touch yet", w, h, shot("before"))
        for slot in (2, 5, 5, 1, 0):
            nx, ny = finger_at(s, *CENTERS[slot], w, h)
            print(f"  finger {nx:.4f},{ny:.4f} -> {tap_log(s)[-1]}", flush=True)
            expect_cursor(s, slot, f"tap slot {slot}", w, h, shot(f"slot{slot}"))
        # Boundaries in actual window pixels at 1024x576, where the main
        # screen runs 128..895. The mapper sends the inclusive endpoint
        # 896 to logical 255 and the first art pixels of the right half,
        # 512 and 513, to the left panel's last column, so the hit
        # rectangles give up that column and row. Each case starts from a
        # cursor the tap would visibly move.
        if args.case == "six":
            finger_px(s, 896, 100, w, h)
            expect_cursor(s, 0, "black column past the art", w, h)
            finger_px(s, 895, 100, w, h)
            expect_cursor(s, 1, "last art column", w, h)
            finger_px(s, 510, 100, w, h)
            expect_cursor(s, 0, "left panel near its edge", w, h)
            for px in (511, 512, 513):
                finger_at(s, *CENTERS[5], w, h)
                finger_px(s, px, 100, w, h)
                expect_cursor(s, 5, f"ambiguous column {px}", w, h)
            finger_px(s, 514, 100, w, h)
            expect_cursor(s, 1, "right panel past the ambiguity", w, h)
            finger_px(s, 320, 432, w, h)  # just below the last left panel
            expect_cursor(s, 1, "below the last panel", w, h)
            finger_px(s, 320, 428, w, h)
            expect_cursor(s, 4, "last panel near its bottom", w, h)
            finger_at(s, *CENTERS[2], w, h)
        else:
            finger_at(s, 128, 10, w, h); expect_cursor(s, 1, "edge 128", w, h)
            finger_at(s, 64, 48, w, h); expect_cursor(s, 2, "edge y48", w, h)
        # Below the panels, and outside the main screen entirely.
        finger_at(s, 128, 180, w, h)
        s.cmd({"cmd": "finger", "x": 0.02, "y": 0.5, "frames": 3}); s.step(10)
        expect_cursor(s, 2, "margins", w, h)
        # A held finger is one tap, and the direction pad still works.
        before = len(tap_log(s))
        finger_at(s, *CENTERS[3], w, h, frames=40)
        assert len(tap_log(s)) == before + 1, tap_log(s)[before:]
        expect_cursor(s, 3, "held finger", w, h)
        s.press("LEFT", 2); s.step(10)
        expect_cursor(s, 2, "direction pad after tap", w, h)
        if args.case == "phone":
            return
        # Context menu and switch: taps neither act nor go stale.
        s.press("UP", 2); s.step(10)
        s.press("A", 10); s.step(60)
        before = len(tap_log(s))
        finger_at(s, *CENTERS[5], w, h)
        assert len(tap_log(s)) == before, tap_log(s)
        s.press("B", 10); s.step(60)
        expect_cursor(s, 0, "context tap not stale", w, h, shot("context"))
        s.press("A", 10); s.step(40); s.press("DOWN", 10); s.step(40)
        s.press("A", 10); s.step(60)
        before = len(tap_log(s))
        finger_at(s, *CENTERS[1], w, h)
        assert len(tap_log(s)) == before, tap_log(s)
        s.press("B", 10); s.step(60)
        expect_cursor(s, 0, "switch tap not stale", w, h, shot("switch"))
        # The open panel owns every tap, however short. A one-frame and a
        # zero-frame press used to queue a main tap and drop the finger in
        # the same pump, so checking current touch state selected Starly
        # under the panel; main touch now stays off for the whole span,
        # including the slide out. The protocol injects one finger, so an
        # overlapping second finger cannot be driven here, but it faces
        # the same disabled queue.
        s.cmd({"cmd": "panel", "open": True}); s.step(10)
        if out: s.shot(shot("panel-open"))
        before = len(tap_log(s))
        for frames, x, y in ((1, 0.69117647, 0.17015707),
                             (0, 0.69117647, 0.42146597), (3, None, None)):
            if x is None:
                finger_at(s, *CENTERS[1], w, h, frames=frames)
            else:
                s.cmd({"cmd": "finger", "x": x, "y": y, "frames": frames}); s.step(10)
        finger_at(s, *CENTERS[4], w, h, frames=1)  # uncovered, still the panel's
        assert len(tap_log(s)) == before, tap_log(s)[before:]
        s.cmd({"cmd": "panel", "open": False})
        finger_at(s, *CENTERS[1], w, h, frames=1)  # during the slide guard
        assert len(tap_log(s)) == before, tap_log(s)[before:]
        s.step(20)
        expect_cursor(s, 0, "covered member, short taps", w, h, shot("covered"))
        finger_at(s, *CENTERS[1], w, h, frames=1)
        expect_cursor(s, 1, "one-frame tap after the slide", w, h)
        finger_at(s, *CENTERS[0], w, h)
        # A panel ball that also lands on a different member runs the ball
        # alone: this point is slot 2's ball and slot 4's panel, and the
        # ball opens Summary.
        s.cmd({"cmd": "panel", "open": True}); s.step(10)
        vx, vy, vw, vh = view_rect(w, h)
        px = vx + int(0.325 * vw) + 28 / 256 * int(0.675 * vw)
        py = vy + int(0.05 * vh) + 100 / 192 * int(0.9 * vh)
        s.cmd({"cmd": "finger", "x": px / w, "y": py / h, "frames": 3}); s.step(160)
        assert "POKEMON_SUMMARY_SCREEN" in s.heaps(), sorted(k for k in s.heaps() if k)
        if out: s.shot(shot("panel-ball-summary"))
        print(f"  panel ball -> Summary, log {tap_log(s)[-1:]}", flush=True)
        s.press("B", 1)
        d = first_tap_frame(s, 5, w, h)
        print(f"  first tap after Summary at +{d}", flush=True)
        assert d == 20, d
        s.step(5)  # let the cursor sprite present
        assert "PARTY_MENU" in s.heaps()
        expect_cursor(s, 5, "first usable frame after Summary", w, h,
                      shot("summary-return"))
        # Leaving with the panel open used to leave the close guard running
        # into the next visit, which ate its first taps. The list takes
        # input at +20, and a finger lands a pump after a key, so reentry
        # has to match the closed control exactly rather than lag it.
        reentry = []
        for panel_open in (True, False):
            s.cmd({"cmd": "panel", "open": panel_open}); s.step(10)
            s.press("B", 1); s.step(60)
            assert "PARTY_MENU" not in s.heaps() and "FIELD1" in s.heaps()
            s.press("A", 1)
            d = first_tap_frame(s, 5, w, h)
            print(f"  reentry after panel {'open' if panel_open else 'closed'}"
                  f" exit: first tap at +{d}", flush=True)
            reentry.append(d)
            s.step(5)
            expect_cursor(s, 5, "reentry tap", w, h)
            finger_at(s, *CENTERS[0], w, h)
        assert reentry == [21, 21], reentry


# --- Poketch shutdown -------------------------------------------------------

def panel_crop(s, path):
    """The open Poketch screen alone, so field animation cannot hide a change."""
    s.cmd({"cmd": "panel", "open": True})
    s.step(5)
    s.shot(path)
    s.cmd({"cmd": "panel", "open": False})
    s.step(5)
    return R.crop_image(R.load_image(path), [360, 60, 600, 450])


def poketch_heaps(s):
    return {k: (v["size"], v.get("used"), v.get("blocks"))
            for k, v in s.heaps().items() if k and k.startswith("POKETCH")}


def bag_round_trip(s, cursor):
    if cursor is None:
        s.open_menu(3)
    s.press("A", 1)
    s.step(60)
    assert "BAG" in s.heaps() and "POKETCH_MAIN" not in s.heaps(), sorted(k for k in s.heaps() if k)
    s.press("B", 1)
    s.step(60)
    assert "FIELD1" in s.heaps() and "POKETCH_MAIN" in s.heaps(), sorted(k for k in s.heaps() if k)


def run_poketch(args):
    """Shutdown loops and persistence for one Poketch app.

    Only an idle digital watch may take the fast shutdown, so the Counter
    and Dot Artist cases check the other half of the promise: their own
    save-on-free work still runs, and what they stored comes back.
    """
    tmp = tempfile.mkdtemp(prefix="dz-poketch-")
    save = make_save(os.path.join(tmp, "save.sav"), args.app)
    with Session("poketch-" + args.app, args.game, save,
                 work_root=args.work_root) as s:
        s.boot()
        start = panel_crop(s, os.path.join(tmp, "start.bmp"))
        heaps0 = poketch_heaps(s)
        assert set(heaps0) == {"POKETCH_MAIN", "POKETCH_APP"}, heaps0

        def touch(x, y, frames=3):
            s.cmd({"cmd": "touch", "x": x, "y": y, "frames": frames})
            s.step(10)

        if args.app == "counter":
            for _ in range(3):
                touch(114, 128)
        elif args.app == "dot":
            for x, y in ((20, 20), (28, 20), (36, 28), (100, 90)):
                touch(x, y)
        else:
            # A held screen touch lights the backlight. The menu opens as
            # soon as it ends, so shutdown has to cope with that activity.
            touch(100, 90, frames=10)
        changed = panel_crop(s, os.path.join(tmp, "changed.bmp"))
        if args.app != "digital":
            assert changed != start, f"{args.app} touch changed nothing"

        # Repeated Bag shutdowns, then Party, with no heap drift: a leaked
        # task or block would show up in the block counts.
        cursor = None
        for _ in range(3):
            bag_round_trip(s, cursor)
            cursor = "bag"
        s.press("UP", 10)
        s.step(60)
        s.press("A", 1)
        s.step(60)
        assert "PARTY_MENU" in s.heaps(), sorted(k for k in s.heaps() if k)
        s.press("B", 1)
        s.step(60)
        s.press("B", 10)
        s.step(60)
        assert poketch_heaps(s) == heaps0, (heaps0, poketch_heaps(s))
        if args.app != "digital":
            after = panel_crop(s, os.path.join(tmp, "after.bmp"))
            assert after == changed, f"{args.app} state did not survive the Bag"

        if args.app == "digital":
            # The red buttons switch apps, which must never take the system
            # shutdown path. Switch away and back, then shut down for real.
            touch(240, 128)
            s.step(180)
            assert set(poketch_heaps(s)) == {"POKETCH_MAIN", "POKETCH_APP"}
            touch(240, 64)
            s.step(180)
            assert poketch_heaps(s) == heaps0, (heaps0, poketch_heaps(s))
            # The start menu keeps its cursor on Party, one above the Bag.
            s.open_menu(1)
            bag_round_trip(s, "bag")
            s.press("B", 10)
            s.step(60)
            assert poketch_heaps(s) == heaps0, (heaps0, poketch_heaps(s))

        if args.app == "dot":
            # Save and reload: the dots come from the save, not from memory.
            s.cmd({"cmd": "save"})
            s.save = s.c.save_path
            s.boot()
            assert panel_crop(s, os.path.join(tmp, "reloaded.bmp")) == changed
    print(f"poketch {args.app}: ok", flush=True)


def check_task_trace(path):
    """Prove no callback outlives its Poketch owner, or fail loudly.

    Every task carries a serial from its add, so a reused slot or a reused
    arena address cannot pass for the task that held it before. At each
    free the checker looks at the live table itself: no task may still
    point at the owner, no graphics task may still wrap it, and an app
    free leaves only the system's own graphics work. The one exception is
    the system main task, which frees the system and then deletes itself,
    so its delete has to be the next scheduler record. Missing scheduler
    lines, unpaired frees and reuse before a free all fail too, because a
    trace that lost its evidence shouldn't look clean.
    """
    import re
    live, seen, bad, events = {}, set(), [], []
    owners, gtasks, counts = {}, {}, {"add": 0, "dispatch": 0, "delete": 0}
    pending_main = None
    graphics = None
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    for i, line in enumerate(lines):
        m = re.search(r"\[tasktrace\] (\w+) task=(\S+) mgr=(\S+) serial=(\d+) cb=(\S+) param=(\S+)", line)
        if m:
            what, task, mgr, serial, cb, param = m.groups()
            serial = int(serial)
            counts[what] += 1
            if pending_main is not None and not (what == "delete" and serial == pending_main):
                bad.append((i, "system main task did not delete itself next", line.strip()))
            if what == "delete" and serial == pending_main:
                pending_main = None
            if what == "add":
                if serial in seen or (task, mgr) in {(t, g) for t, g, c, p in live.values()}:
                    bad.append((i, "task slot reused while live", line.strip()))
                seen.add(serial)
                live[serial] = (task, mgr, cb, param)
            elif what == "delete":
                if serial not in live:
                    bad.append((i, "delete of a task that isn't live", line.strip()))
                live.pop(serial, None)
            elif what == "dispatch":
                if serial not in live or live[serial] != (task, mgr, cb, param):
                    bad.append((i, "deleted or reused task dispatched", line.strip()))
            continue
        m = re.search(r"\[poketchtrace\] ([\w-]+) owner=(\S+) related=(\S+) value=(-?\d+)", line)
        if not m:
            continue
        what, owner, related, value = m.groups()
        events.append((what, owner, related, int(value)))
        if what in ("system-create", "app-init"):
            for addr in (owner, related) if what == "system-create" else (owner,):
                if addr in owners:
                    bad.append((i, "address reused before its free", line.strip()))
                owners[addr] = what
            if what == "system-create":
                graphics = related
        elif what == "gtask-start":
            if owner in gtasks:
                bad.append((i, "graphics task reused before its free", line.strip()))
            gtasks[owner] = related
        elif what == "gtask-free":
            if gtasks.pop(owner, None) is None:
                bad.append((i, "graphics task freed without a start", line.strip()))
            if any(p == owner for t, g, c, p in live.values()):
                bad.append((i, "task still points at a freed graphics task", line.strip()))
        elif what.endswith("-free"):
            if owners.pop(owner, None) is None:
                bad.append((i, "owner freed without a create", line.strip()))
            direct = [sr for sr, (t, g, c, p) in live.items() if p == owner]
            if what == "system-free" and len(direct) == 1:
                pending_main = direct[0]
            elif direct:
                bad.append((i, f"tasks {direct} survive {what}", line.strip()))
            if any(r == owner for r in gtasks.values()):
                bad.append((i, "graphics task still wraps a freed owner", line.strip()))
            if what == "app-free" and any(r != graphics for r in gtasks.values()):
                bad.append((i, "app graphics task survives the app", line.strip()))
            if what in ("graphics-free", "system-free") and gtasks:
                bad.append((i, "graphics tasks survive the system", line.strip()))
    assert all(counts.values()), f"missing scheduler evidence: {counts}"
    assert events, "no Poketch trace; is SIM_TASK_TRACE reaching the game?"
    assert pending_main is None, "system main task never deleted itself"
    assert not bad, bad[:10]
    return events


def test_trace_checker():
    """Negative controls: each doctored trace has to fail."""
    good = [
        "[poketchtrace] system-create owner=0x1 related=0x2 value=0",
        "[tasktrace] add task=0xa mgr=0xm serial=1 cb=0xc param=0x1",
        "[tasktrace] add task=0xb mgr=0xm serial=2 cb=0xd param=0x2",
        "[tasktrace] dispatch task=0xa mgr=0xm serial=1 cb=0xc param=0x1",
        "[tasktrace] delete task=0xb mgr=0xm serial=2 cb=0xd param=0x2",
        "[poketchtrace] graphics-free owner=0x2 related=(nil) value=0",
        "[poketchtrace] system-free owner=0x1 related=(nil) value=0",
        "[tasktrace] delete task=0xa mgr=0xm serial=1 cb=0xc param=0x1",
        "[poketchtrace] system-create owner=0x1 related=0x2 value=0",
        "[tasktrace] add task=0xa mgr=0xm serial=3 cb=0xc param=0x1",
        "[tasktrace] dispatch task=0xa mgr=0xm serial=3 cb=0xc param=0x1",
    ]

    def run(lines):
        fd, path = tempfile.mkstemp(prefix="dz-trace-")
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n")
        try:
            check_task_trace(path)
            return True
        except AssertionError:
            return False
        finally:
            os.unlink(path)

    assert run(good)
    cases = {
        "no scheduler lines": [l for l in good if "tasktrace" not in l],
        "no free markers": [l for l in good if "-free" not in l],
        # The old post-render task survives into the generation that
        # reuses its address, which address-only checking used to accept.
        "old task after reuse": [l for l in good if "delete task=0xb" not in l][:8]
        + good[8:] + ["[tasktrace] dispatch task=0xb mgr=0xm serial=2 cb=0xd param=0x2"],
        "deleted serial dispatched": good
        + ["[tasktrace] dispatch task=0xa mgr=0xm serial=1 cb=0xc param=0x1"],
        "graphics wrapper after backing free": good[:4]
        + ["[poketchtrace] gtask-start owner=0x3 related=0x2 value=4"] + good[4:],
        "unpaired graphics task free": good
        + ["[poketchtrace] gtask-free owner=0x9 related=0x2 value=4"],
    }
    for label, lines in cases.items():
        assert not run(lines), f"checker accepted: {label}"
    print("trace checker: negative controls ok", flush=True)


def run_poketch_trace(args):
    """Close the field while the Poketch is really busy, under the trace.

    A warp shuts the field down at once, so touching a red button and
    warping a few frames later catches the conceal task, an app that's
    still initializing and the reveal, none of which a settled test sees.
    The trace says which state each shutdown started from, so the test
    asserts the busy states really happened rather than hoping the delays
    still land there.
    """
    tmp = tempfile.mkdtemp(prefix="dz-poketch-trace-")
    save = make_save(os.path.join(tmp, "save.sav"), "digital")
    with Session("poketch-trace", args.game, save, env={"SIM_TASK_TRACE": "1"},
                 prj={"FieldFastRebuild": args.fast},
                 work_root=args.work_root) as s:
        s.boot(settle=60)

        def warp(label):
            reply = s.cmd({"cmd": "warp", "map": "MAP_HEADER_JUBILIFE_CITY",
                           "x": 164, "z": 756, "dir": "DIR_NORTH",
                           "_expect_error": True})
            assert reply.get("ok") is not False, (label, reply)
            for _ in range(60):
                s.step(10)
                if "POKETCH_APP" in s.heaps():
                    break
            s.step(240)
            print(f"  {label}: back in the field", flush=True)

        def switch(delay, y=128):
            s.cmd({"cmd": "touch", "x": 240, "y": y, "frames": 3})
            if delay:
                s.step(delay)

        warp("idle watch")
        # A held backlight touch, then straight out. The palette task runs
        # inline, which the trace shows, and the release lands after it.
        s.cmd({"cmd": "touch", "x": 100, "y": 90, "frames": 10})
        warp("backlight")
        switch(2)
        warp("conceal task live")
        switch(8)
        warp("app shutting down")       # returns on the Counter
        switch(12, y=64)
        warp("app initializing")        # returns on the watch, or Counter
        switch(15)
        warp("reveal")
        # A settled switch, checked by app id rather than heap names.
        switch(0, y=64)
        s.step(240)
        # Battle and back with the watch enabled.
        R.start_battle_cmd(s.c, {"cmd": "start_battle", "spec_path": os.path.join(
            ROOT, "tools", "battle", "specs", "visual_super_effective.json")})
        for _ in range(200):
            s.step(30)
            if (s.state().get("battle") or {}).get("waiting"):
                break
        assert s.state().get("app") == "battle", s.state()
        s.cmd({"cmd": "battle_decide", "battler": 0, "action": "run"})
        for _ in range(200):
            s.step(30)
            if s.state().get("app") == "field" and "POKETCH_APP" in s.heaps():
                break
        s.step(240)
        assert s.state().get("app") == "field", s.state()
        warp("after battle")
        stderr = s.c.stderr_path
    test_trace_checker()
    events = check_task_trace(stderr)
    shutdowns = [v for w, o, r, v in events if w == "shutdown"]
    loaded = [v for w, o, r, v in events if w == "app-loaded"]
    print(f"poketch trace: shutdowns {shutdowns} loaded {loaded} "
          f"events {len(events)}", flush=True)
    # systemState*100000 + subState*10000 + appState*1000 + (appID+1)*10 + fast.
    # The busy four are the conceal task (1/1), an app mid-shutdown (1/3,
    # app state 3), an app still initializing (2/1, app state 1) and the
    # reveal (2/2). Only the idle watch, the backlight, the battle and the
    # warp after it take the fast path, and the app ids show the red
    # buttons really selected the Counter and came back.
    if args.fast == "true":
        assert shutdowns == [102011, 102011, 112010, 133010, 211010, 222110,
                             102011, 102011], shutdowns
        assert 10 in loaded and loaded[-1] == 0, loaded
    else:
        assert all(v % 10 == 0 for v in shutdowns), shutdowns
        assert [v // 10 for v in shutdowns] == [10201, 10201, 11201, 13301,
                                                21101, 22211, 10201, 10201], shutdowns
    kinds = [w for w, o, r, v in events]
    assert kinds.count("gtask-start") == kinds.count("gtask-free"), kinds
    assert kinds.count("system-create") == kinds.count("system-free") + 1
    assert kinds.count("graphics-free") == kinds.count("system-free")
    assert kinds.count("app-init") == kinds.count("app-free") + 1
    return shutdowns, loaded


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("timing", help="first accepted B and heap trace for Bag and Party")
    t.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev", "main"))
    t.add_argument("--save", default=None)
    t.add_argument("--watch", type=int, default=1)
    t.add_argument("--layout", default="wide")
    t.add_argument("--widebag", default="1")
    t.add_argument("--fast", default="true", choices=("true", "false"))
    t.add_argument("--g2", default="0")
    t.add_argument("--apps", default="bag,party")
    t.add_argument("--lo", type=int, default=8)
    t.add_argument("--hi", type=int, default=40)
    t.add_argument("--seq", default="")
    t.add_argument("--panel", action="store_true")
    t.add_argument("--out", default="")
    t.add_argument("--work-root", default=None)
    t.add_argument("--expect-bag", type=int, default=None)
    t.add_argument("--expect-party", type=int, default=None)
    p = sub.add_parser("party-tap", help="direct Party selection through real finger routing")
    p.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev", "main"))
    p.add_argument("--case", default="six", choices=("six", "phone", "small", "dual", "unsupported"))
    p.add_argument("--g2", default="0")
    p.add_argument("--seq", default="")
    p.add_argument("--work-root", default=None)
    k = sub.add_parser("poketch", help="Poketch shutdown loops and persistence")
    k.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev", "main"))
    k.add_argument("--app", default="digital", choices=("digital", "counter", "dot"))
    k.add_argument("--work-root", default=None)
    j = sub.add_parser("poketch-trace", help="busy Poketch shutdowns under the task trace")
    j.add_argument("--game", default=os.path.join(ROOT, "build_linux_dev", "main"))
    j.add_argument("--fast", default="true", choices=("true", "false"))
    j.add_argument("--work-root", default=None)
    args = ap.parse_args()
    if args.cmd == "timing":
        run_timing(args)
    elif args.cmd == "party-tap":
        run_party_tap(args)
    elif args.cmd == "poketch":
        run_poketch(args)
    elif args.cmd == "poketch-trace":
        run_poketch_trace(args)
    print("test_menu_timing: PASS")


if __name__ == "__main__":
    main()
