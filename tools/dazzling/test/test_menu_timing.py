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


def make_save(out, app="digital", src=None, dot=None):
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
    assert heap not in s.heaps(), (heap, sorted(s.heaps()))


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
        assert heap not in s.heaps(), ("return", heap, d, sorted(s.heaps()))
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
    args = ap.parse_args()
    if args.cmd == "timing":
        run_timing(args)
    print("test_menu_timing: PASS")


if __name__ == "__main__":
    main()
