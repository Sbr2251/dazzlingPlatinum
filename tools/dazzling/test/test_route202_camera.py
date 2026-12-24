#!/usr/bin/env python3
"""Math regression for Route 202's scenic Gen 5 camera zones.

Route 202 is only one chunk tall, so its three beats (Alice's clearing,
Blossom Brook, and the Jubilife exit) sit close enough together that a
careless set of boxes either dips back to the base camera between them or
is still pulling on the camera across a seam. This test parses the actual
zone table and Gen 5 base camera, replays ComputeTarget's box, progress,
and overlap rules plus the per-frame easing, and projects the important
tiles into a 16:9 frame. It pins the joins and the cutscene margins, not
just the numbers in the table.

Usage: python3 tools/dazzling/test/test_route202_camera.py
"""

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ZONES_C = (ROOT / "src/overlay005/field_camera_zones.c").read_text()
CAMERA_C = (ROOT / "src/overlay005/field_camera.c").read_text()
EVENTS = json.loads((ROOT / "res/field/maps/route_202/events.json").read_text())

OFFSETS = ("pitch", "yaw", "distance", "fov", "near", "far", "target_y", "target_z", "horizon")
FAILURES = []
CHECKS = 0


def check(name, condition, detail=""):
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(f"{name}: {detail}" if detail else name)


def number(text):
    """One zone-table initializer as a float, in degrees or world units."""
    text = text.strip()
    match = re.fullmatch(r"(-?)F32_DEG_TO_IDX\((-?[\d.]+)\)", text)
    if match:
        return (-1 if match.group(1) else 1) * float(match.group(2))
    match = re.fullmatch(r"FX32_CONST\((-?[\d.]+)\)", text)
    if match:
        return float(match.group(1))
    if text == "FX32_ONE":
        return 1.0
    return float(text)


def parse_zones():
    table = ZONES_C[ZONES_C.index("sCameraZones[] = {"):]
    zones = []
    for block in re.findall(r"\{([^{}]*\.mapHeaderID[^{}]*)\}", table):
        block = re.sub(r"//[^\n]*", "", block)
        fields = dict(re.findall(r"\.(\w+)\s*=\s*([^,]+),", block))

        def num(name, default=0.0):
            return number(fields[name]) if name in fields else default

        zones.append({
            "header": fields["mapHeaderID"].strip(),
            "axis": fields["axis"].strip(),
            "fade": num("fadeTiles"),
            "x0": num("x0"), "z0": num("z0"), "x1": num("x1"), "z1": num("z1"),
            "progress_start": num("progressStart"), "progress_end": num("progressEnd"),
            "pitch": num("pitchDelta"), "yaw": num("yawDelta"),
            "distance": num("distanceDelta"), "fov": num("fovDelta"),
            "near": num("nearDelta"), "far": num("farDelta"),
            "target_y": num("targetOffsetY"), "target_z": num("targetOffsetZ"),
            "horizon": num("horizonWeight"),
            "gen5_only": fields.get("gen5Only", "").strip() == "TRUE",
        })
    return zones


def parse_base():
    """The Gen 5 CAMERA_TYPE_DEFAULT preset, which the zone comments lag behind."""
    match = re.search(
        r"case CAMERA_TYPE_DEFAULT:\s*case CAMERA_TYPE_SLIGHTLY_ZOOMED_OUT:(.*?)break;",
        CAMERA_C, re.S)
    if not match:
        raise AssertionError("Gen 5 default camera preset not found")
    block = match.group(1)

    def grab(pattern):
        return float(re.search(pattern, block).group(1))

    return {
        "pitch": -grab(r"cameraAngle\.x = \(u16\)\(-F32_DEG_TO_IDX\((-?[\d.]+)\)\)"),
        "distance": grab(r"distance = FX32_CONST\((-?[\d.]+)\)"),
        "fov": grab(r"verticalFov = \(u16\)F32_DEG_TO_IDX\((-?[\d.]+)\)"),
        "near": grab(r"nearPlaneDist = FX32_ONE \* (\d+)"),
        "far": grab(r"farPlaneDist = FX32_ONE \* (\d+)"),
    }


ZONES = parse_zones()
BASE = parse_base()
ROUTE = [z for z in ZONES if z["header"] == "MAP_HEADER_ROUTE_202"]


# ComputeTarget, in float. The C works in fx32 and angle indices, so its
# results can differ by a fixed-point step, but every margin checked here is
# orders of magnitude larger than that. The final pitch/distance/FOV clamps
# aren't modelled because Route 202 never comes near them; a check below
# confirms that rather than assuming it.
def box_weight(coord, low, high, fade):
    outside = low - coord if coord < low else coord - high if coord > high else 0.0
    if outside == 0.0:
        return 1.0
    if fade == 0 or outside >= fade:
        return 0.0
    return 1.0 - outside / fade


def zone_weight(zone, x, z):
    weight = (box_weight(x, zone["x0"], zone["x1"], zone["fade"])
              * box_weight(z, zone["z0"], zone["z1"], zone["fade"]))
    start, end = zone["progress_start"], zone["progress_end"]
    if start != end:
        coord = x if zone["axis"] == "CAMERA_ZONE_AXIS_X" else z
        weight *= max(0.0, min(1.0, (coord - start) / (end - start)))
    return weight


def target(x, z, header="MAP_HEADER_ROUTE_202"):
    weighted = [(zone_weight(zone, x, z), zone) for zone in ZONES if zone["header"] == header]
    weighted = [(w, zone) for w, zone in weighted if w]
    total = sum(w for w, _ in weighted)
    out = {key: sum(w * zone[key] for w, zone in weighted) for key in OFFSETS}
    if total > 1.0:  # overlapping zones cross-fade by weighted average
        out = {key: value / total for key, value in out.items()}
    return out, total


def ndc(dx, dz, offsets, height=0.0, aspect=16 / 9):
    """Project a point relative to the player into normalized screen space.

    Same model as test_sandgem_escort.py: the camera sits south of the
    player looking north, fov is the vertical half-FOV, and a tile is 16
    world units. Route 202 keeps yaw at 0, so there's no yaw term to carry.
    """
    pitch = math.radians(-(BASE["pitch"] + offsets["pitch"]))
    distance = BASE["distance"] + offsets["distance"]
    camera = (0.0,
              offsets["target_y"] + distance * math.sin(pitch),
              offsets["target_z"] + distance * math.cos(pitch))
    point = (dx * 16, height, dz * 16)
    view = tuple(point[i] - camera[i] for i in range(3))
    depth = -view[1] * math.sin(pitch) - view[2] * math.cos(pitch)
    up = view[1] * math.cos(pitch) - view[2] * math.sin(pitch)
    tangent = math.tan(math.radians(BASE["fov"] + offsets["fov"]))
    return view[0] / (depth * tangent * aspect), up / (depth * tangent)


def ground_extent(offsets):
    """Tiles of ground visible north and south of the player, at the centre."""
    extent = []
    for edge in (1.0, -1.0):
        low, high = -40.0, 15.0
        for _ in range(80):
            mid = (low + high) / 2
            if ndc(0, mid, offsets)[1] > edge:
                low = mid
            else:
                high = mid
        extent.append((low + high) / 2)
    return -extent[0], extent[1]


def half_width(offsets, dz=0.0):
    return 1.0 / abs(ndc(1, dz, offsets)[0])


def ease_along(points, frames_per_tile):
    """Replay EaseToward (1/EASE_DIVISOR of the gap per rendered frame).

    The camera snaps to the target on a fresh field load, then each frame
    the player moves and the offsets chase the new target. A running field
    task freezes the update entirely, which is how the cutscene checks use
    the value this returns at a trigger.
    """
    divisor = int(re.search(r"#define EASE_DIVISOR (\d+)", ZONES_C).group(1))
    current = target(*points[0])[0]
    largest = {key: 0.0 for key in OFFSETS}
    for start, end in zip(points, points[1:]):
        tiles = max(abs(end[0] - start[0]), abs(end[1] - start[1]))
        frames = max(1, round(tiles * frames_per_tile))
        for frame in range(1, frames + 1):
            x = start[0] + (end[0] - start[0]) * frame / frames
            z = start[1] + (end[1] - start[1]) * frame / frames
            goal = target(x, z)[0]
            for key in OFFSETS:
                step = (goal[key] - current[key]) / divisor
                current[key] += step
                largest[key] = max(largest[key], abs(step))
    return current, largest


def event(local_id):
    return next(obj for obj in EVENTS["object_events"] if obj.get("id") == local_id)


def main():
    check("base_camera", BASE == {"pitch": -50.0, "distance": 415.0, "fov": 13.3,
                                  "near": 35.0, "far": 1700.0}, str(BASE))
    check("three_zones", len(ROUTE) == 3, str(len(ROUTE)))
    check("gen5_only", all(zone["gen5_only"] for zone in ROUTE),
          "the stock camera keeps its own framing")
    check("no_yaw_or_clip_changes",
          all(zone[key] == 0 for zone in ROUTE for key in ("yaw", "near", "far")))
    check("shared_x_envelope",
          len({(z["x0"], z["x1"], z["fade"]) for z in ROUTE}) == 1,
          str([(z["x0"], z["x1"], z["fade"]) for z in ROUTE]))

    # The joins. A shared x envelope with z cores one fade apart makes each
    # cross-fade a partition of unity, so the interior weight is exactly the
    # x envelope: no normalization, and no dip toward base between beats.
    worst_sum = 0.0
    interior_error = 0.0
    for tenth_x in range(1600, 1911, 5):
        x = tenth_x / 10
        envelope = box_weight(x, ROUTE[0]["x0"], ROUTE[0]["x1"], ROUTE[0]["fade"])
        for tenth_z in range(8000, 8311, 5):
            z = tenth_z / 10
            _, total = target(x, z)
            worst_sum = max(worst_sum, total)
            if 804.0 <= z <= 825.0:
                interior_error = max(interior_error, abs(total - envelope))
    check("weights_never_overshoot", worst_sum <= 1.0 + 1e-9, f"sum reached {worst_sum:.4f}")
    check("interior_is_partition_of_unity", interior_error < 1e-9,
          f"weight left the x envelope by {interior_error:.4f} between z=804 and 825")

    # Continuity, measured rather than argued. The steepest place on the
    # route is the northern fade, where the exit plateau has to be back at
    # base before the seam; everything else is gentler.
    slopes = {key: 0.0 for key in OFFSETS}
    for tenth_x in range(1600, 1911, 5):
        for tenth_z in range(8000, 8311, 5):
            x, z = tenth_x / 10, tenth_z / 10
            for dx, dz in ((0.01, 0.0), (0.0, 0.01)):
                ahead = target(x + dx, z + dz)[0]
                behind = target(x - dx, z - dz)[0]
                for key in OFFSETS:
                    slopes[key] = max(slopes[key],
                                      abs(ahead[key] - behind[key]) / (2 * (dx + dz)))
    check("target_slopes_are_gentle",
          slopes["pitch"] <= 2.0 + 1e-6 and slopes["distance"] <= 8.0 + 1e-6
          and slopes["fov"] <= 0.4 + 1e-6 and slopes["target_z"] <= 2.4 + 1e-6,
          f"per tile: " + ", ".join(f"{k} {slopes[k]:.2f}" for k in ("pitch", "distance", "fov", "target_z")))

    # No seam influence at either end, from either side. Sandgem's plaza
    # zone and Jubilife's boulevard zone have no weight at the border rows,
    # so the camera crossing in either direction is the plain Gen 5 base.
    for z in (799.5, 800, 801, 830, 831, 831.5):
        for x in range(160, 192):
            offsets, total = target(x, z)
            check(f"route_base_at_{x}_{z}", total == 0 and not any(offsets.values()),
                  f"weight {total}")
    for header, rows in (("MAP_HEADER_JUBILIFE_CITY", (798, 799)),
                         ("MAP_HEADER_SANDGEM_TOWN", (832, 833))):
        for z in rows:
            for x in range(160, 192):
                check(f"{header}_base_at_{x}_{z}", target(x, z, header)[1] == 0)

    # The three beats, at the tiles that define them.
    alice, _ = target(180, 825)
    brook, _ = target(175, 811)
    exit_cam, _ = target(174, 804)
    check("brook_is_the_reveal",
          brook["pitch"] == 7.5 and brook["distance"] == 26 and brook["fov"] == 1.1
          and brook["target_z"] == -8, str(brook))
    check("bridge_fully_settled",
          all(target(x, z)[0] == brook for x in (173, 175, 176) for z in (810, 811, 812, 813)),
          "the camera shouldn't still be moving on the bridge")
    check("exit_wider_than_alice_quieter_than_brook",
          half_width(alice) < half_width(exit_cam) < half_width(brook)
          and alice["pitch"] < exit_cam["pitch"] < brook["pitch"]
          and ground_extent(alice)[0] < ground_extent(exit_cam)[0] < ground_extent(brook)[0],
          f"half-widths {half_width(alice):.2f}/{half_width(exit_cam):.2f}/{half_width(brook):.2f} tiles")
    check("clamps_never_bind",
          -75 < BASE["pitch"] + brook["pitch"] < -6
          and 92 < BASE["distance"] + brook["distance"] < 1800
          and 4 < BASE["fov"] + brook["fov"] < 22)

    # Alice. The old single zone was at 3/4 weight on the northernmost
    # trigger row, and the plain base camera leaves her waiting tile at the
    # edge of the frame, so "quiet" here means keeping that framing rather
    # than dropping to base. Every trigger row has to show her when the
    # lesson locks the player, and lose her before the script removes her.
    counterpart = event("LOCALID_COUNTERPART")
    waiting = (counterpart["x"], counterpart["z"])
    check("waiting_tile", waiting == (170, 827), str(waiting))
    coord = EVENTS["coord_events"][0]
    check("trigger_tiles", (coord["x"], coord["z"], coord["width"], coord["length"]) == (180, 825, 1, 5))
    old_at_825 = {key: 0.0 for key in OFFSETS} | {"pitch": 6.5 * .75, "distance": 15 * .75,
                                                   "fov": .8 * .75, "horizon": .75}
    new_waiting = ndc(waiting[0] - 180, waiting[1] - 825, alice)
    old_waiting = ndc(waiting[0] - 180, waiting[1] - 825, old_at_825)
    check("alice_framing_kept",
          max(abs(new_waiting[i] - old_waiting[i]) for i in range(2)) < 0.01,
          f"waiting tile moved from {old_waiting} to {new_waiting}")
    check("alice_beat_has_no_target_shift", alice["target_y"] == alice["target_z"] == 0)
    for z in range(825, 830):
        offsets = target(180, z)[0]
        centre = ndc(waiting[0] - 180, waiting[1] - z, offsets)
        check(f"alice_visible_at_trigger_z{z}",
              -0.92 < centre[0] < 1 and abs(centre[1]) < 1, f"centre at {centre}")
        # Route202_Movement_Arc1AliceExitSouth/ViaNorth, pinned in detail by
        # test_sandgem_escort.py. 24 world units is a generous sprite top.
        end_z = 837 if z == 829 else z + 10
        ground = ndc(184 - 180, end_z - z, offsets)
        head = ndc(184 - 180, end_z - z, offsets, height=24)
        check(f"alice_removed_off_screen_z{z}", ground[1] < -1.15 and head[1] < -1.0,
              f"ground {ground[1]:.3f}, sprite top {head[1]:.3f} NDC")

    # Trainers keep their sight tiles readable. Tristan looks south down
    # the west side from the brook cross-fade; Natalie sits in the east
    # grass in Alice's quieter beat, and Logan looks across the bridge's north end.
    for local_id, (dx, dz) in (("LOCALID_YOUNGSTER_TRISTAN", (0, 1)), ("LOCALID_LASS_NATALIE", (0, 1)),
                               ("LOCALID_YOUNGSTER_LOGAN", (1, 0))):
        trainer = event(local_id)
        for step in range(1, trainer["trainer"]["sight_range"] + 1):
            x, z = trainer["x"] + dx * step, trainer["z"] + dz * step
            centre = ndc(trainer["x"] - x, trainer["z"] - z, target(x, z)[0])
            check(f"{local_id}_seen_from_{x}_{z}",
                  abs(centre[0]) < 0.9 and abs(centre[1]) < 0.6, f"centre at {centre}")

    # What the brook reveal actually shows at 16:9, and what it costs. The
    # pool's west bank, the east channel, the north signpost, and the exit
    # corridor all sit comfortably inside the frame from the bridge centre.
    sign = event("LOCALID_ARROW_SIGNPOST_JUBILIFE_CITY")
    for name, tile in (("pool_west_bank", (169, 811)), ("east_channel", (181, 811)),
                       ("jubilife_signpost", (sign["x"], sign["z"])),
                       ("exit_corridor", (174, 800)), ("wayside_behind", (173, 815))):
        centre = ndc(tile[0] - 175, tile[1] - 811, brook)
        check(f"brook_shows_{name}", abs(centre[0]) < 0.85 and abs(centre[1]) < 0.85,
              f"{tile} at {centre}")
    base_offsets = {key: 0.0 for key in OFFSETS}
    check("brook_opens_the_view",
          ground_extent(brook)[0] > ground_extent(base_offsets)[0] + 5
          and half_width(brook) > half_width(base_offsets) + 1.5,
          f"north ground {ground_extent(base_offsets)[0]:.1f} -> {ground_extent(brook)[0]:.1f} tiles, "
          f"half-width {half_width(base_offsets):.1f} -> {half_width(brook):.1f}")
    # Occlusion, at the centre ray: a 2.58-tile tree card hides
    # height/tan(pitch) tiles of ground behind it. The brook pitch adds
    # about a tenth of a tile over the old zone's full weight, which is why
    # the reveal leans on distance, FOV, and the target shift instead.
    def tree_shadow(offsets):
        return 2.58 / math.tan(math.radians(-(BASE["pitch"] + offsets["pitch"])))
    check("brook_occlusion_stays_modest",
          tree_shadow(brook) - tree_shadow({key: 0.0 for key in OFFSETS} | {"pitch": 6.5}) < 0.12,
          f"{tree_shadow(brook):.2f} tiles behind a tree card")
    check("player_stays_near_centre",
          all(abs(ndc(0, 0, offsets)[1]) < 0.12 for offsets in (alice, brook, exit_cam)),
          str([round(ndc(0, 0, o)[1], 3) for o in (alice, brook, exit_cam)]))

    # The exit: Jubilife's first tiles are already in frame at the signpost,
    # so walking north doesn't feel like entering a corridor blind.
    for name, tile in (("seam", (174, 800)), ("jubilife_south", (174, 795)),
                       ("signpost", (sign["x"], sign["z"]))):
        centre = ndc(tile[0] - 174, tile[1] - 804, exit_cam)
        check(f"exit_shows_{name}", abs(centre[0]) < 0.9 and abs(centre[1]) < 0.9,
              f"{tile} at {centre}")

    # Easing at real speeds. With the default 60 fps speed fix, walking is
    # 16 rendered frames a tile, running 8, and the fastest bike gear 4
    # (MovementAction_InitWalk doubles the logic durations). Even the bike
    # keeps every per-frame step small, and the base rows before each seam
    # give the offsets time to die away -- which matters northbound, where
    # Jubilife's entry cinematic snapshots whatever camera it finds.
    northbound = [(185, 831), (185, 825), (165, 825), (165, 819), (175, 819), (175, 799.5)]
    southbound = [(175, 799.5), (175, 819), (165, 819), (165, 825), (185, 825), (185, 831.5)]
    east_grass = [(175, 809), (188, 809), (188, 811), (191, 811), (191, 818), (182, 818)]
    for frames, label, seam_pitch in ((16, "walk", 0.02), (8, "run", 0.12), (4, "bike", 0.65)):
        for name, path in (("northbound", northbound), ("southbound", southbound),
                           ("east_grass", east_grass)):
            end, largest = ease_along(path, frames)
            check(f"{label}_{name}_steps_are_smooth",
                  largest["pitch"] < 0.40 and largest["distance"] < 1.6
                  and largest["fov"] < 0.08 and largest["target_z"] < 0.5,
                  "largest frame step: " + ", ".join(
                      f"{k} {largest[k]:.3f}" for k in ("pitch", "distance", "fov", "target_z")))
            if name != "east_grass":
                check(f"{label}_{name}_seam_residual",
                      abs(end["pitch"]) < seam_pitch and abs(end["distance"]) < 2.5
                      and abs(end["horizon"]) < 0.13,
                      f"pitch {end['pitch']:.3f} deg, distance {end['distance']:.2f} at the border")
    # Running straight at the northernmost trigger is the worst case for
    # easing lag, because the task freezes the camera the moment it fires.
    arrived, _ = ease_along([(181, 831), (181, 825), (180, 825)], 8)
    centre = ndc(waiting[0] - 180, waiting[1] - 825, arrived)
    check("alice_visible_with_easing_lag", -0.92 < centre[0] and abs(centre[1]) < 1,
          f"centre at {centre} with pitch {arrived['pitch']:.2f} of {alice['pitch']}")

    if FAILURES:
        print(f"{len(FAILURES)} of {CHECKS} Route 202 camera checks failed:")
        for failure in FAILURES:
            print(f"  FAIL {failure}")
        return 1
    print(f"All {CHECKS} Route 202 camera checks passed "
          f"(Alice half-width {half_width(alice):.1f} tiles, brook {half_width(brook):.1f} "
          f"with {ground_extent(brook)[0]:.1f} tiles of ground north, "
          f"exit {half_width(exit_cam):.1f}; both seams pure base).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
