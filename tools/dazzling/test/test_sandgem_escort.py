#!/usr/bin/env python3
"""Coordinate regression for Alice's post-lab Sandgem-to-Route-202 escort.

The scripted walks themselves were always continuous; the teleport came from
where they ended. Alice stopped nine tiles north of the player, which was off
screen for the stock camera but plainly visible in the default Gen 5 Sandgem
framing, and Route 202 then spawned a second object ten tiles west when the
player crossed the zone seam. This test parses the field scripts and events,
replays every leg over the real collision grids, and pins the seam and camera
margins that make the handoff continuous.

Usage: python3 tools/dazzling/test/test_sandgem_escort.py
"""

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/lake_verity"))
import mapdata  # noqa: E402

SANDGEM = (ROOT / "res/field/maps/sandgem_town/scripts.s").read_text()
ROUTE202 = (ROOT / "res/field/maps/route_202/scripts.s").read_text()
SANDGEM_EVENTS = json.loads((ROOT / "res/field/maps/sandgem_town/events.json").read_text())
ROUTE202_EVENTS = json.loads((ROOT / "res/field/maps/route_202/events.json").read_text())

DIRS = {"North": (0, -1), "South": (0, 1), "West": (-1, 0), "East": (1, 0)}
FAILURES = []
CHECKS = 0


def check(name, condition, detail=""):
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILURES.append(f"{name}: {detail}" if detail else name)


def block(source, label):
    """The commands under one script label, up to the next label or EndMovement."""
    match = re.search(rf"^{re.escape(label)}:\n(.*?)(?=^\S|\Z)", source, re.M | re.S)
    if not match:
        raise AssertionError(f"missing label {label}")
    lines = []
    for line in match.group(1).splitlines():
        line = line.split("//", 1)[0].strip()
        if line:
            lines.append(line)
    return lines


def replay(source, label, start):
    """Replay a movement block as (time, x, z) waypoints, one unit per tile.

    WalkNormal, Delay8 and WalkOnSpotNormal all take about one tile-time, so
    the replay is exact enough to catch a shared tile or a dead stop. Unknown
    actions fail loudly instead of being silently skipped.
    """
    x, z = start
    time = 0
    points = [(0, x, z)]
    tiles = [(x, z)]
    actions = []
    for line in block(source, label):
        if line == "EndMovement":
            break
        match = re.fullmatch(r"(WalkNormal|Delay8|WalkOnSpotNormal)(North|South|West|East)?(?: (\d+))?", line)
        if not match:
            raise AssertionError(f"{label}: unhandled movement {line!r}")
        kind, direction, count = match.group(1), match.group(2), int(match.group(3) or 1)
        actions.append((kind, direction, count))
        for _ in range(count):
            time += 1
            if kind == "WalkNormal":
                dx, dz = DIRS[direction]
                x, z = x + dx, z + dz
                tiles.append((x, z))
            points.append((time, x, z))
    return points, tiles, actions


def position_at(points, time):
    if time >= points[-1][0]:
        return points[-1][1], points[-1][2]
    segment = points[int(time)]
    following = points[int(time) + 1]
    fraction = time - segment[0]
    return (segment[1] + (following[1] - segment[1]) * fraction,
            segment[2] + (following[2] - segment[2]) * fraction)


def collision_and_chunks():
    groups = json.loads((ROOT / "res/field/maps/groups.json").read_text())[0]
    wanted = {"MAP_HEADER_SANDGEM_TOWN", "MAP_HEADER_ROUTE_202"}
    chunks = {}
    permissions = {}
    for cz, row in enumerate(groups["headers"]):
        for cx, header in enumerate(row):
            if header not in wanted:
                continue
            chunks[header] = (cx, cz)
            map_id = int(groups["maps"][cz][cx].removeprefix("MAP_"))
            raw = (ROOT / f"res/field/mapmodels/data/map_data_{map_id:03d}.bin").read_bytes()
            grid = mapdata.read_permissions(mapdata.unpack(raw)["permissions"])
            for lz in range(32):
                for lx in range(32):
                    permissions[(cx * 32 + lx, cz * 32 + lz)] = grid[lz][lx]
    return chunks, permissions


def camera_ndc(dx, dz, pitch, distance, fov, aspect=16 / 9, target_y=0, target_z=0):
    """Project a ground point relative to the player into normalized screen space.

    The field camera sits south of the player and looks north; fov is the
    vertical half-FOV the game passes as sin/cos. One tile is 16 world units.
    """
    angle = math.radians(pitch)
    camera = (0, target_y + distance * math.sin(angle), target_z + distance * math.cos(angle))
    point = (dx * 16, 0, dz * 16)
    view = tuple(point[i] - camera[i] for i in range(3))
    depth = -view[1] * math.sin(angle) - view[2] * math.cos(angle)
    up = view[1] * math.cos(angle) - view[2] * math.sin(angle)
    tangent = math.tan(math.radians(fov))
    return view[0] / (depth * tangent * aspect), up / (depth * tangent)


# Cameras the escort can actually run under, from field_camera.c and the
# Sandgem plaza zone in field_camera_zones.c. The zone holds its full-weight
# offsets while a script runs, so the plaza case is the removal's worst case;
# the stock case is Gen5FieldCamera off. DebugWideCamera is a debug pull-back
# and doesn't count.
CAMERAS = {
    "gen5_sandgem_plaza": dict(pitch=44.0, distance=430.0, fov=14.3, target_y=8, target_z=-8),
    "gen5_base": dict(pitch=50.0, distance=415.0, fov=13.3),
    "stock": dict(pitch=59.0515, distance=666.922, fov=8.0914),
}


def event(events, local_id):
    return next(obj for obj in events["object_events"] if obj.get("id") == local_id)


def main():
    chunks, permissions = collision_and_chunks()
    check("seam_chunks", chunks == {"MAP_HEADER_SANDGEM_TOWN": (5, 26), "MAP_HEADER_ROUTE_202": (5, 25)},
          str(chunks))

    # Starts: OnTransition repositions Alice, and the player steps one tile
    # south of the lab door warp when leaving.
    start = re.search(r"SetObjectEventPos LOCALID_COUNTERPART, (\d+), (\d+)", SANDGEM)
    alice_start = (int(start.group(1)), int(start.group(2)))
    door = next(w for w in SANDGEM_EVENTS["warp_events"]
                if w["id"] == "WARP_SANDGEM_TOWN_POKEMON_RESEARCH_LAB")
    player_start = (door["x"], door["z"] + 1)
    check("starts", (alice_start, player_start) == ((168, 845), (168, 843)), f"{alice_start} {player_start}")

    waiting_event = event(ROUTE202_EVENTS, "LOCALID_COUNTERPART")
    waiting = (waiting_event["x"], waiting_event["z"])
    check("waiting_tile", waiting == (170, 827), str(waiting))
    check("waiting_facing", waiting_event["initial_dir"] == "DIR_EAST"
          and waiting_event["movement_type"] == "MOVEMENT_TYPE_LOOK_EAST")

    alice_points, alice_tiles, _ = replay(SANDGEM, "SandgemTown_Movement_Arc1AliceLeadNorth", alice_start)
    player_points, player_tiles, player_actions = replay(
        SANDGEM, "SandgemTown_Movement_Arc1PlayerFollowNorth", player_start)
    player_end = player_tiles[-1]

    # The whole point: the Sandgem object ends where Route 202 places its own.
    check("alice_reaches_waiting_tile", alice_tiles[-1] == waiting, f"{alice_tiles[-1]} != {waiting}")
    check("player_stops_south_of_seam", player_end == (185, 832), str(player_end))
    check("script_never_crosses_player", all(z >= 832 for _, z in player_tiles),
          "a zone change mid-script would clone Alice and spawn the second one")
    check("alice_crosses_on_foot", (184, 832) in alice_tiles and (184, 831) in alice_tiles)

    # Pacing: the player walks continuously to the seam, with Alice ahead of
    # them and never on the same tile. The old path stood still at the corner
    # for two tile-times while Alice turned north beside them.
    travel = [action for action in player_actions if action[0] == "WalkNormal"]
    check("player_travel_has_no_dead_stop",
          player_actions[:len(travel)] == travel and sum(a[2] for a in travel) == 32, str(player_actions))
    separations = []
    for step in range(0, alice_points[-1][0] * 20 + 1):
        time = step / 20
        rx, rz = position_at(alice_points, time)
        px, pz = position_at(player_points, time)
        separations.append(math.hypot(rx - px, rz - pz))
    check("escort_never_overlaps", min(separations) >= 1.0, f"closest {min(separations):.2f} tiles")
    check("alice_leads_through_corridor",
          position_at(alice_points, 32)[1] < position_at(player_points, 32)[1])

    # Route 202: every coord-event row still meets the player at (179, z), the
    # unreachable stock walk-back returns to the waiting tile, and Alice's exit
    # after the lesson is unchanged.
    coord = ROUTE202_EVENTS["coord_events"][0]
    check("coord_event_unchanged",
          (coord["script"], coord["x"], coord["z"], coord["width"], coord["length"],
           coord["var"], coord["value"])
          == ("Route202_CoordEvent_CatchingTutorial", 180, 825, 1, 5, "VAR_ROUTE_202_STATE", 0), str(coord))
    route_tiles = []
    for z in range(825, 830):
        _, tiles, _ = replay(ROUTE202, f"Route202_Movement_CounterpartWalkToPlayerZ{z}", waiting)
        check(f"approach_z{z}", tiles[-1] == (179, z), str(tiles[-1]))
        route_tiles += tiles
        _, tiles, _ = replay(ROUTE202, f"Route202_Movement_CounterpartPushPlayerAndWalkBackZ{z}", (179, z))
        check(f"walk_back_z{z}", tiles[-1] == waiting, str(tiles[-1]))
        route_tiles += tiles
        exit_label = "Route202_Movement_Arc1AliceExitViaNorth" if z == 829 else "Route202_Movement_Arc1AliceExitSouth"
        _, tiles, _ = replay(ROUTE202, exit_label, (179, z))
        check(f"lesson_exit_z{z}", tiles[-1][0] == 184, str(tiles[-1]))
        route_tiles += tiles

    # Scripted walks ignore collision, so the grids have to be checked here.
    # Tall grass counts as walkable; Alice waits beside it and crosses it.
    for name, tiles in (("alice", alice_tiles), ("player", player_tiles), ("route202", route_tiles)):
        blocked = sorted({tile for tile in tiles if permissions.get(tile, 0x8000) & 0x8000})
        check(f"{name}_path_walkable", not blocked, f"blocked {blocked}")

    # Nobody stands on a signpost, a trainer or a pilgrim either.
    obstacles = {}
    for events in (SANDGEM_EVENTS, ROUTE202_EVENTS):
        for obj in events["object_events"]:
            if obj.get("id") != "LOCALID_COUNTERPART":
                obstacles[(obj["x"], obj["z"])] = obj.get("id") or obj["graphics_id"]
    for name, tiles in (("alice", alice_tiles), ("player", player_tiles), ("route202", route_tiles)):
        hits = sorted({f"{tile} {obstacles[tile]}" for tile in tiles if tile in obstacles})
        check(f"{name}_path_clear_of_objects", not hits, "; ".join(hits))

    # Camera margins at the widest layout (16:9; 4:3 is narrower), allowing
    # half a tile for Alice's sprite. She must be off screen when Sandgem
    # removes her and when the zone change spawns her -- from every tile the
    # player can cross at -- but back in frame at the coord event, or the
    # lesson would lock the player for nobody.
    for camera, settings in CAMERAS.items():
        removal = camera_ndc(waiting[0] + 0.5 - player_end[0], waiting[1] - player_end[1], **settings)[0]
        check(f"{camera}_removal_off_screen", removal < -1.04, f"sprite edge at {removal:.3f} NDC")
        for crossing_x in range(184, 190):
            spawn = camera_ndc(waiting[0] + 0.5 - crossing_x, waiting[1] - 831, **settings)[0]
            check(f"{camera}_spawn_off_screen_x{crossing_x}", spawn < -1.0, f"sprite edge at {spawn:.3f} NDC")
        for z in range(825, 830):
            centre = camera_ndc(waiting[0] - 180, waiting[1] - z, **settings)[0]
            check(f"{camera}_visible_at_trigger_z{z}", -1.0 < centre < 1.0, f"centre at {centre:.3f} NDC")

    # The old endpoint really was the bug, which keeps the margins honest.
    old = camera_ndc(184 - 184, 827 - 836, **CAMERAS["gen5_sandgem_plaza"])
    check("old_endpoint_was_visible", abs(old[0]) < 1 and abs(old[1]) < 1, str(old))

    # Arc 1 gives both player genders the same Alice and the same path: the
    # active blocks don't branch on gender, and neither map pins her graphics.
    active = (block(SANDGEM, "SandgemTown_OnFrame_ExitLab")
              + block(ROUTE202, "Route202_CoordEvent_CatchingTutorial")
              + block(ROUTE202, "Route202_CheckStartCatchingTutorial"))
    check("no_gender_branch", not any("Gender" in line or "GENDER_" in line for line in active), str(active))
    # Alice is the protagonist you did not pick, so her graphics are set in one shared place; neither map may pin its own.
    for name, source in (("sandgem", SANDGEM), ("route202", ROUTE202)):
        check(f"{name}_alice_graphics_not_pinned", "SetVar VAR_OBJ_GFX_ID_0" not in source)

    # Cues and story state stay exactly as they were.
    escort = block(SANDGEM, "SandgemTown_OnFrame_ExitLab")
    for command in ("ApplyMovement LOCALID_COUNTERPART, SandgemTown_Movement_Arc1AliceNotice",
                    "Message SandgemTown_Text_Arc1AliceThisWay",
                    "CallCommonScript CommonScript_SetCounterpartBGM",
                    "WaitMovement",
                    "CallCommonScript CommonScript_FadeToDefaultMusic_3",
                    "RemoveObject LOCALID_COUNTERPART",
                    "SetVar VAR_SANDGEM_TOWN_STATE, 2",
                    "ReleaseAll"):
        check(f"escort_keeps_{command.split()[0]}_{command.split()[-1]}", command in escort, str(escort))
    check("escort_waits_before_removal",
          escort.index("WaitMovement", 4) < escort.index("RemoveObject LOCALID_COUNTERPART"))
    lesson_end = block(ROUTE202, "Route202_Arc1AliceExitWalk")
    check("lesson_state_unchanged",
          "SetVar VAR_ROUTE_202_STATE, 1" in lesson_end
          and any(line.startswith("SetVar VAR_ARC1_PROGRESS, 12") for line in lesson_end), str(lesson_end))

    if FAILURES:
        print(f"{len(FAILURES)} of {CHECKS} Sandgem escort checks failed:")
        for failure in FAILURES:
            print(f"  FAIL {failure}")
        return 1
    print(f"All {CHECKS} Sandgem escort checks passed "
          f"(Alice {alice_start} -> {waiting} in {alice_points[-1][0]} tiles, player {player_start} -> {player_end}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
