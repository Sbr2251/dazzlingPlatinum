#!/usr/bin/env python3
"""Port Gen 5-inspired outdoor time-of-day lighting curves to Dazzling Platinum.

Updates ``res/field/lighting/lighting_set_000.json`` (the primary Sinnoh
outdoor lighting set used by 102 towns, cities, lakes, forests, and routes,
including Cowboy Solaceon) while leaving indoor/cave/Distortion World sets
(001-004) and custom wave-2 route sets (005-010) untouched.

Lighting curve design (15 time-of-day keyframes, endTime in 2s units):
  - Midnight / Night (00:00-04:00, 24:00): rich readable deep-indigo
    (L0=(10,11,21), Amb=(8,9,14), Emi=(6,7,12)) with warm amber L2=(24,19,2)
    so emissive windows and Cowboy Solaceon's oil lanterns pop cleanly without
    crushing shadows.
  - Dawn / Morning (04:30-11:30): cool lavender-indigo transitioning to crisp
    high-clarity morning sunlight.
  - Midday (12:00-15:00): vibrant Gen 5 daylight (L0=(28,28,27), Diff=(17,17,17),
    Amb=(10,11,11), Emi=(12,12,12)) with clean directional contrast.
  - Golden Hour / Sunset / Dusk (15:30-18:30): warm golden-amber sunlight
    (L0=(27,20,12) -> (25,15,9) -> (20,12,12)) with L2=(18,9,0) kicking in
    at dusk.
  - Evening / Twilight (19:00-20:00): smooth violet-indigo ramp into night
    with warm glowing L2=(14,7,0) -> (16,10,0).
"""

from __future__ import annotations

import argparse
import json
import pathlib
from typing import Any

# Keyframes indexed by endTime (in 2-second units since midnight).
# Each tuple: (L0_rgb, L2_rgb, diffuse_rgb, ambient_rgb, specular_rgb, emission_rgb)
GEN5_OUTDOOR_CURVE: dict[int, tuple[
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
    tuple[int, int, int],
]] = {
    0:     ((10, 11, 21), (24, 19,  2), (12, 13, 18), ( 8,  9, 14), (12, 13, 18), ( 6,  7, 12)),
    7200:  ((10, 11, 21), ( 0,  1,  9), (12, 13, 18), ( 8,  9, 14), (12, 13, 18), ( 6,  7, 12)),
    8100:  ((13, 12, 21), ( 0,  4,  9), (12, 12, 16), (10, 10, 14), (11, 11, 16), ( 8,  8, 12)),
    9000:  ((18, 16, 22), ( 0,  2, 10), (14, 13, 15), (10, 10, 12), (13, 12, 15), (11, 11, 13)),
    14400: ((23, 23, 25), ( 0,  1, 10), (15, 15, 16), ( 9, 10, 11), (15, 15, 16), (12, 12, 13)),
    20700: ((26, 26, 25), ( 1,  1, 11), (16, 16, 16), (10, 10, 10), (16, 16, 16), (12, 12, 12)),
    21600: ((28, 28, 27), ( 2,  2, 12), (17, 17, 17), (10, 11, 11), (18, 18, 18), (12, 12, 12)),
    27000: ((28, 27, 25), ( 2,  2, 13), (17, 17, 16), (10, 11, 10), (18, 18, 17), (12, 12, 11)),
    27900: ((27, 24, 19), ( 4,  4, 10), (17, 16, 14), (11, 10, 10), (17, 16, 14), (12, 11, 10)),
    30600: ((27, 20, 12), ( 3,  4,  9), (17, 14, 11), (11, 10,  9), (17, 14, 12), (12, 10,  8)),
    32400: ((25, 15,  9), ( 4,  5,  7), (16, 13, 10), (11,  9,  9), (16, 13, 11), (10,  8,  7)),
    33300: ((20, 12, 12), (18,  9,  0), (14, 12, 12), (10,  9, 11), (14, 12, 13), ( 8,  7,  9)),
    34200: ((14, 11, 17), (14,  7,  0), (13, 12, 15), ( 9,  9, 13), (13, 12, 15), ( 7,  7, 11)),
    36000: ((11, 11, 20), (16, 10,  0), (12, 13, 17), ( 8,  9, 14), (12, 13, 17), ( 6,  7, 12)),
    43200: ((10, 11, 21), (24, 19,  2), (12, 13, 18), ( 8,  9, 14), (12, 13, 18), ( 6,  7, 12)),
}


def _rgb(rgb: tuple[int, int, int]) -> dict[str, int]:
    r, g, b = rgb
    for ch_name, ch_val in (("red", r), ("green", g), ("blue", b)):
        if not (0 <= ch_val <= 31):
            raise ValueError(f"RGB555 channel {ch_name}={ch_val} out of range [0, 31]")
    return {"red": r, "green": g, "blue": b}


def apply_curve(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    updated: list[dict[str, Any]] = []
    for entry in entries:
        et = entry["endTime"]
        if et not in GEN5_OUTDOOR_CURVE:
            raise KeyError(f"Unexpected endTime {et} in lighting set")
        l0, l2, diff, amb, spec, emi = GEN5_OUTDOOR_CURVE[et]

        new_entry = json.loads(json.dumps(entry))
        new_entry["lights"][0]["color"] = _rgb(l0)
        new_entry["lights"][2]["color"] = _rgb(l2)
        new_entry["diffuseColor"] = _rgb(diff)
        new_entry["ambientColor"] = _rgb(amb)
        new_entry["specularColor"] = _rgb(spec)
        new_entry["emissionColor"] = _rgb(emi)
        updated.append(new_entry)
    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=pathlib.Path,
        default=pathlib.Path(__file__).resolve().parents[2],
        help="Repository root (defaults to two levels above this script)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Validate without writing")
    args = parser.parse_args()

    target = args.root / "res" / "field" / "lighting" / "lighting_set_000.json"
    with target.open("r", encoding="utf-8") as f:
        data = json.load(f)

    updated = apply_curve(data)

    if not args.dry_run:
        with target.open("w", encoding="utf-8") as f:
            json.dump(updated, f, indent=4)
            f.write("\n")
        print(f"Updated {target} ({len(updated)} keyframes)")
    else:
        print(f"Dry-run OK for {target} ({len(updated)} keyframes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
