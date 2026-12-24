#!/usr/bin/env python3
"""Play Route 202 live, end to end, in the headless macOS build.

Walks real tiles with a follower out: Alice's scene from all five rows, both encounter bands, Tristan, the steps, the bridge, the
crest into Jubilife and back, the terrace, every hop lane, and the blocked cheeks beside the steps. The route comes from
r202_layout.bfs, so a layout change re-plans the walk; heights are compared with the layout at every tile.

  python3 tools/route_202/playtest.py [--out DIR] [--only NAME]
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools/route_202"), str(ROOT / "tools/dazzling/test"), str(ROOT / "tools/dazzling/test/gen5")]
import driver as D  # noqa: E402
import r202_layout as L  # noqa: E402
import walk_inspect as W  # noqa: E402

# An early save, before anyone on the route has been beaten. The bundled fixture is a finished game, where Tristan stays quiet.
EARLY = Path("~/dz-team.noindex/parity-hudgame/.parity-out/saves/A1-03_route201_to_sandgem.sav").expanduser()
if EARLY.exists():
    D.FIXTURE_SAVE = str(EARLY)
KEYS = {(0, 1): "DOWN", (0, -1): "UP", (1, 0): "RIGHT", (-1, 0): "LEFT"}
P = L.perms()
OCC = {v for k, v in L.EV.items() if k != "Alice"}


class Play:
    def __init__(self, out, state, progress):
        self.out, self.fail, self.battles = Path(out), [], []
        self.s = D.Session(str(ROOT / "build_macos/main"), tempfile.mkdtemp(prefix="r202-"), D.Settings(
            "r202", scale=4, interactive_fx=True, env_extra={
                "SIM_RENDERER": "gpu", "SIM_FX_TEXPACK": "1", "SIM_FX_GEN5_CAMERA": "1", "SIM_FX_FOLLOWER": "1", "SIM_FIXED_RTC": "2026-01-02T12:00:00"}), "r202")
        self.s.boot()
        self.s.cmd({"cmd": "set_party", "slot": 0, "species": "SPECIES_DEINO", "level": 40})
        self.s.cmd({"cmd": "set_follower", "enabled": True})
        self.var("VAR_ROUTE_202_STATE", state)
        self.var("VAR_ARC1_PROGRESS", progress)

    def var(self, name, value):
        self.s.cmd({"cmd": "set_var", "name": name, "value": value})

    def warp(self, x, z, d="DIR_NORTH"):
        W._warp_with_retry(self.s, "MAP_HEADER_ROUTE_202", 160 + x, 800 + z, d)
        self.step(60)

    def step(self, n):
        self.s.cmd({"cmd": "step", "frames": n})

    def at(self):
        q = self.s.state()["player"]
        return q["x"] - 160, q["z"] - 800, q["pos_fx"][1] / 65536 - 1.0

    def shot(self, name):
        b = self.out / f"{name}.bmp"
        self.s.screenshot(str(b))
        w, h, rgb = W.load_rgb(str(b))
        W.save_rgb_png(str(self.out / f"{name}.png"), w, h, rgb)
        b.unlink()

    def settle(self, name=""):
        """Finish battles and dialogue; returns True if something interrupted the walk."""
        hit = fought = False
        for _ in range(400):
            st = self.s.state()
            if st.get("app") == "battle":
                if not fought:
                    self.battles.append((name, self.last))
                hit = fought = True
                self.s.cmd({"cmd": "win_current_battle", "_expect_error": True})
                self.s.cmd({"cmd": "press", "keys": ["B"], "frames": 6})
                self.step(40)
            elif st.get("app") != "field" or st.get("script") is not None or not st.get("field_ready", True):
                hit = True
                self.s.cmd({"cmd": "press", "keys": ["A"], "frames": 6})
                self.step(16)
            else:
                return hit
        raise RuntimeError(f"{name}: stuck in {self.s.state().get('app')} script {self.s.state().get('script')}")

    def move(self, d, name=""):
        x, z, _ = self.at()
        self.last = (x, z)
        for _ in range(6):
            self.s.cmd({"cmd": "press", "keys": [KEYS[d]], "frames": 10})
            self.step(14)
            self.settle(name)
            nx, nz, h = self.at()
            if (nx, nz) != (x, z):
                return nx, nz, h
        return x, z, self.at()[2]

    def go(self, goal, name, avoid=()):
        for _ in range(12):                               # re-plan after a battle moves a trainer
            x, z, _ = self.at()
            path = plan((x, z), goal, OCC | set(avoid))
            if path is None:
                self.fail.append(f"{name}: no plan from {(x, z)} to {goal}")
                return
            for tile, d in path:
                nx, nz, h = self.move(d, name)
                if (nx, nz) != tile:
                    break
                want = L.surface(nx + .5, nz + .5) if P.get((nx, nz)) != L.M else 1 + deck(nz + .5)
                if abs(h - want) > .07:
                    self.fail.append(f"{name}: height {h:.2f} at {tile}, layout says {want:.2f}")
            if self.at()[:2] == goal:
                return
        self.fail.append(f"{name}: stopped at {self.at()[:2]}, wanted {goal}")

    def blocked(self, x, z, d, name):
        self.warp(x, z)
        if self.move(d, name)[:2] != (x, z):
            self.fail.append(f"{name}: walked through from {(x, z)}")

    def follower(self, name):
        f = self.s.client.cmd({"cmd": "follower_state", "_expect_error": True})
        if not f.get("active"):
            self.fail.append(f"{name}: follower missing ({f})")

    def close(self):
        self.s.close()


def deck(z):
    import blossom_brook as B
    return B.deck_h(z)


def plan(start, goal, occupied):
    prev, q = {start: None}, deque([start])
    while q:
        t = q.popleft()
        if t == goal:
            out = []
            while prev[t]:
                p, d = prev[t]
                out.append((t, d))
                t = p
            return out[::-1]
        for d in KEYS:
            n = (t[0] + d[0], t[1] + d[1])
            if P.get(n) == L.L and d == (0, 1):
                n = (n[0], n[1] + 1)
            elif P.get(n) in (None, L.B, L.R, L.L):
                continue
            if n not in prev and n not in occupied:
                prev[n] = (t, d)
                q.append(n)
    return None


def lesson(out):
    fails = []
    for z in range(25, 30):
        g = Play(out, 0, 11)
        try:
            g.warp(22, z, "DIR_WEST")
            g.last = (22, z)
            for _ in range(2):
                g.s.cmd({"cmd": "press", "keys": ["LEFT"], "frames": 10})
                g.step(14)
            g.step(150)
            if g.s.state().get("script") is None:
                fails.append(f"lesson row {z}: the scene did not start at {g.at()[:2]}")
            g.shot(f"alice_row{z}")
            g.settle(f"lesson {z}")
            objs = str(g.s.client.cmd({"cmd": "objects", "_expect_error": True}))
            g.shot(f"alice_row{z}_after")
            before = g.at()[:2]
            g.go((18, 27), f"after lesson {z}")
            if "COUNTERPART" in objs:
                fails.append(f"lesson row {z}: Alice still on the map")
            print(f"  lesson from row {z}: ended at {before}", flush=True)
            fails += g.fail
        finally:
            g.close()
    return fails


def through(out):
    g = Play(out, 1, 12)
    try:
        g.warp(25, 30)
        g.follower("start")
        for goal, name in (((18, 27), "entrance"), ((14, 27), "first band"), ((4, 24), "hollow"), ((4, 20), "second band"), ((4, 16), "steps"),
                           ((9, 17), "Tristan"), ((14, 15), "bench"), ((14, 11), "bridge"), ((14, 7), "bridge north"), ((14, 1), "crest"),
                           ((14, 9), "back over the crest"), ((14, 18), "bridge south"), ((18, 20), "spur"), ((28, 13), "east meadow"),
                           ((28, 9), "terrace steps"), ((20, 7), "spring lookout"), ((23, 9), "terrace rim")):
            g.go(goal, name)
            g.shot("walk_" + name.replace(" ", "_"))
        g.follower("terrace")
        for x in range(22, 26):
            g.warp(x, 9, "DIR_SOUTH")
            if g.move((0, 1), "terrace hop")[:2] != (x, 11):
                g.fail.append(f"terrace hop x{x}: landed at {g.at()[:2]}")
        for x, z in [(x, 22) for x in range(8, 13)] + [(x, 22) for x in range(21, 25)] + [(x, 21) for x in range(25, 30)]:
            g.warp(x, z, "DIR_SOUTH")
            if g.move((0, 1), "hop")[:2] != (x, z + 2):
                g.fail.append(f"hop {(x, z)}: landed at {g.at()[:2]}")
        g.follower("after hops")
        for x, z, d, name in ((3, 17, (-1, 0), "west cheek"), (5, 18, (1, 0), "east cheek"), (27, 11, (-1, 0), "terrace cheek"), (13, 11, (-1, 0), "west rail"),
                              (15, 10, (1, 0), "east rail"), (10, 5, (-1, 0), "crest bank"), (8, 19, (-1, 0), "hollow drop"), (24, 22, (1, 0), "hop side")):
            g.blocked(x, z, d, name)
        g.warp(14, 1)
        for _ in range(4):
            g.s.cmd({"cmd": "press", "keys": ["UP"], "frames": 10})
            g.step(20)
        g.settle("Jubilife seam")
        if g.s.state()["map"] != "MAP_HEADER_JUBILIFE_CITY":
            g.fail.append(f"Jubilife seam: still on {g.s.state()['map']}")
        g.warp(25, 30)
        for _ in range(8):
            g.s.cmd({"cmd": "press", "keys": ["DOWN"], "frames": 10})
            g.step(20)
        g.settle("Sandgem seam")
        if g.s.state()["map"] != "MAP_HEADER_SANDGEM_TOWN":
            g.fail.append(f"Sandgem seam: still on {g.s.state()['map']}")
        print("  battles:", g.battles, flush=True)
        if EARLY.exists() and not any(6 in (x, x + 1) and 13 < z < 18 for _, (x, z) in g.battles):
            g.fail.append("Tristan never challenged the player")
        if EARLY.exists() and not any(z in (8, 9) and 13 <= x <= 15 for _, (x, z) in g.battles):
            g.fail.append("Logan never challenged the player")
        return g.fail
    finally:
        g.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="/tmp/r202_playtest")
    ap.add_argument("--only", choices=("lesson", "through"))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fails = []
    for name, fn in (("through", through), ("lesson", lesson)):
        if a.only in (None, name):
            print(name, flush=True)
            fails += fn(a.out)
    print("\n".join("FAIL " + f for f in fails) or "PASS: Route 202 plays end to end")
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
