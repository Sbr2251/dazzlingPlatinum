"""Where everything is at Valley Windworks, outside and inside. Builders, scripts and tests all read their places from here.

Rectangles are (x0, z0, x1, z1), the last row and column not included. x runs east, z runs south, heights are in tiles.
"""

# ---------------------------------------------------------------------------------------------------------------- outside
# Four chunks. Tile (0, 0) here is world tile (224, 608).
OX, OZ = 224, 608
CHUNKS = {"MAP_692": (0, 0), "MAP_693": (32, 0), "MAP_036": (0, 32), "MAP_694": (32, 32)}      # matrix cells (7, 19) (8, 19) (7, 20) (8, 20)

GROUND = {                                      # name: (rectangle, height). Edges wander and round off; the walkable middle doesn't move
    "meadow": ((0, 50, 16, 58), 0),             # the way in from Route 205: x 0, z 53..55
    "islet": ((24, 50, 31, 57), 0),
    "north_bank": ((20, 36, 32, 42), 0),
    "turbine_terrace": ((6, 23, 33, 33), 2),
    "pool_terrace": ((4, 8, 30, 20), 4),
    "apron": ((38, 16, 60, 25), 4),
    "forecourt": ((40, 8, 58, 13), 6),
    "east_meadow": ((44, 28, 60, 36), 2),
    "shelf": ((42, 37, 58, 40), 1),
    "east_bank": ((40, 41, 56, 47), 0),
}
DECKS = {                                       # planks and steel over water or air
    "boardwalk": ((16, 53, 24, 55), 0),
    "boardwalk_east": ((31, 51, 42, 53), 0),
    "boardwalk_north": ((40, 47, 42, 51), 0),
    "arch_top": ((26, 45, 29, 47), 1),
    "footbridge": ((30, 17, 38, 19), 4),
}
SLOPES = [                                      # (rectangle, axis, height at the low x or z end, height at the other end, what it looks like)
    ((26, 47, 29, 50), "z", 1, 0, "arch"), ((26, 42, 29, 45), "z", 0, 1, "arch"),
    ((26, 33, 29, 36), "z", 2, 0, "steps"), ((9, 20, 12, 23), "z", 4, 2, "steps"),
    ((47, 13, 51, 16), "z", 6, 4, "grand steps"), ((54, 25, 57, 28), "z", 4, 2, "steps"),
]
HOPS = [((46, 36, 56, 37), 2, 1), ((44, 40, 54, 41), 1, 0)]      # one-way ledges going south: the quick way back down
POOL = (9, 11, 25, 16)                          # the still pool on the pool terrace; the two turbines north of it are mirrored in it
WATERFALL = (32, 6, 37, 7)                      # drops from the height behind the station's level into the gully (32..37, z 7..42)
RIVER_IN, RIVER_OUT = (0, 46, 0, 50), (63, 56, 63, 60)      # where it must meet Route 205's river (west) and Route 206's (east)
STATION = (43, 1, 55, 8)                        # footprint; the front faces south
TURBINES = [(20.0, 45.0, 0, 1.0), (16.0, 25.0, 2, .9), (13.0, 9.5, 4, 1.0), (21.0, 9.5, 4, .8), (46.0, 30.0, 2, .95), (50.0, 53.0, 0, 1.1), (60.5, 6.0, 7, 1.3), (3.0, 14.0, 6, .8)]
#                 x, z of the mast, height of its foot, size. Nothing walkable lies within six tiles north of a mast at the same height.
MAIN_WAY = ((0, 54), (49, 8))
OUT = {                                         # story and items
    "door": (49, 7), "player_arrives": (51, 11), "alice": (49, 9), "cyrus": (50, 9), "looker": (48, 12), "drifloon": (44, 19), "sign": (12, 52),
    "tm24": (24, 28), "potion": (28, 55), "electirizer": (57, 31), "hidden_max_elixir": (6, 17), "honey_tree": (31, 25),
}
GRASS = ["turbine_terrace", "meadow", "east_meadow"]      # tall grass here, off the trail

# ---------------------------------------------------------------------------------------------------------------- inside
# One chunk, MAP_305. Heights: 0 is the hangar's working level, the pit is below it.
FLOORS = {                                      # name: (rectangle, height, what it is made of)
    "bay": ((11, 25, 21, 30), 0, "plate"),
    "west_deck": ((4, 17, 10, 30), 0, "mesh"), "west_link": ((10, 26, 11, 28), 0, "mesh"),
    "east_deck": ((22, 17, 28, 30), 0, "mesh"), "east_link": ((21, 26, 22, 28), 0, "mesh"),
    "low_catwalk": ((15, 11, 17, 25), 0, "mesh"),
    "service": ((11, 8, 21, 11), 0, "plate"),
    "west_landing": ((4, 9, 10, 13), 3, "mesh"),
    "high_catwalk": ((10, 11, 22, 13), 3, "mesh"),      # passes over the low catwalk at x 15..16, z 11..12: both must be walkable there
    "east_landing": ((22, 8, 28, 13), 3, "mesh"),
    "stair_head": ((22, 3, 28, 5), 5, "plate"),
    "control_room": ((9, 2, 22, 8), 5, "plate"),
}
STAIRS = [((5, 13, 7, 17), "z", 3, 0), ((24, 5, 26, 8), "z", 5, 3)]
FAN = (16.0, 18.0, -3.0, 6.5)                   # x, z, height and radius of the great turbine, lying flat and turning in its round pit
PIT = (16.0, 18.0, -6.0, 7.5)
IN = {
    "exit": (15, 29), "bolt_holes": (12, 5), "generator": (11, 3), "drag_marks": (10, 5), "loading_door": (9, 4), "cage": (14, 3), "minun": (13, 3),
    "worker": (17, 3), "alice": (16, 5), "cyrus": (18, 5), "kahn": (19, 4), "kahn_trigger": [(21, 3), (21, 4)], "pc_west": (12, 7), "pc_east": (18, 7),
}
