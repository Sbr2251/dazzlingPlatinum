# Old Chateau

The inside of the Old Chateau (MAP_509 to MAP_519), rebuilt after the Strange House of Black 2 / White 2: moonlight on broken
boards, violet candles, furniture that moves while you're away, and one room that somebody still keeps clean.

    ~/.venvs/desmume/bin/python tools/old_chateau/build_chateau.py            # write maps, textures, animations, event positions
    ~/.venvs/desmume/bin/python tools/old_chateau/build_chateau.py --print    # floor plans and what can be reached
    ~/.venvs/desmume/bin/python tools/old_chateau/build_chateau.py --check    # shipped files match this source

- `rooms.py`: one function per map. Floors, walls, furniture and lights, and with them where people can stand.
- `house.py`: the mesh, its baked light, and every piece of furniture.
- `textures.py`: the pictures. Light, shadow, webs and stains carry their own transparency.
- `build_chateau.py`: collision, heights, `PLACES` (where every item, person, sign and warp stands), and output.

## The way through

The chandelier has come down across the stairs and a barricade cuts the hall in two, so the only way on is the library behind it. Half
way through, `OldChateauSideRooms_SomethingMoves` sets `FLAG_OLD_CHATEAU_HALL_MOVED`. From then on `MapMatrix_MoveChateauFurniture`
loads MAP_690 instead of MAP_509: the barricade is gone and the chandelier is up and lit.

`FLAG_OLD_CHATEAU_DINING_MOVED` does the same for the dining room (MAP_510 / MAP_691). It flips each time the hall loads, because a
map loads before its own scripts run.

## The Alpha

`ALPHA_SLOT_OLD_CHATEAU` (level 26): Chandelure, Gengar or Mismagius, at the head of the dining table.

## The girl

She stands on the gallery the first time you climb the stairs, and comes back when you take the Gengarite from the clean room. The
old man in the dining room and the twin in the east bedrooms are Platinum's own, with their old chances of appearing.
