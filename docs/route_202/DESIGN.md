# Route 202: Blossom Brook, climbed and crossed

Climb out of Sandgem's hollow, meet a spring-fed waterfall and a blossom bridge on the plateau, then crest the hill and see Jubilife
below. Each beat sits at a different height, and one trail connects them. An independent critic approved this design before it was built.

| Beat | Local tiles | Height | What it does |
|---|---|---|---|
| Hollow | x20-29 z24-31 | 0 | The trail arrives from Sandgem under a curving rock wall |
| Lesson | x8-20 z25-29 | 0 | Alice's scene; the trail shows on the far side of a grass band three tiles deep |
| Climb | x3-5 z17-23 | 0 to 1 | A second band, then log steps up through the cliff |
| Wayside | x2-16 z13-22 | 1 | Tristan at the top of the steps, then the bench and the brook |
| Bridge and falls | x9-21 z7-14 | 1 / 2 | An arched bridge three wide, on the axis of Jubilife's stairs, beside a 1.4-tile fall |
| Terrace (optional) | x19-29 z4-11 | 2 | Steps from the east meadow; the spring, the big blossom, a view back, and hops down |
| Crest | x10-17 z0-9 | 1 to 0 | The ground runs down to the city stairs |

Petals drift from the big blossom over the falls and down to the bench: following them upstream leads to the spring.

## Map

`#` blocked, `"` encounter grass, `v` hop, `S` steps or a sign, `~` water, `=` bridge, `T` Alice's trigger or Tristan. The right-hand block is
height in half tiles. Print it with `python3 tools/route_202/r202_layout.py`.

```
     00000000001111111111222222222233
     01234567890123456789012345678901
  0  ##########........##############   h 00000000000000000000222222222222
  1  ##########........##############   h 00000000000000000000222222222222
  2  ##########......S.##############   h 22222222220000000000444444444444
  3  ##########........##############   h 22222222220000000000444444444444
  4  ##"""""".#.......##...""""....##   h 22222222221111111144444444444444
  5  ##"""""".#.......####""""""...##   h 22222222221111111144444444444444
  6  ##P""""""#.......####""""""...##   h 22222222222222222244444444444444
  7  ##""""""".........#...""""....##   h 22222222222222222244444444444444
  8  ##"""""".##.L....F###.........##   h 22222222222222222244444444444444
  9  ##""""......#===######........##   h 22222222222222222244444444444444
 10  ##~~~~~~~~~~~===~~~~~#vvvv#SSS##   h 22222222222222222222222222244422
 11  ##~~~~~~~~~~~===~~~~~.."""#SSS##   h 22222222222222222222222222222222
 12  ##....~~~~~~~===~~~~~."""""...##   h 22222222222222222222222222222222
 13  ##....T.....#===#####"""""".."##   h 22222222222222222222222222222222
 14  ##...............####"""""..""##   h 22222222222222222222222222222222
 15  ##........###...S####"""".."""##   h 22222222222222222222222222222222
 16  ##...............####"""""."""##   h 22222222222222222222222222222222
 17  ###SSS#..........###..""""""""##   h 22222222222222222222222222222222
 18  ###SSS##........####.N""""""""##   h 00000000222222222222222222222222
 19  ##"...##..............."""""""##   h 00000000222222222222222222222222
 20  ##"...##..O.............""""""##   h 00000000222222222222222222222222
 21  ##""""##................."""""##   h 00000000222222222222222222222222
 22  ##""""##.................vvvvv##   h 00000000222222222222222220000000
 23  ##""""##vvvvv########vvvv.....##   h 00000000000002222222200000000000
 24  ##"...##.....########.........##   h 00000000000000000000000000000000
 25  ##"...........""""".T....S....##   h 00000000000000000000000000000000
 26  ##"............"""..T.........##   h 00000000000000000000000000000000
 27  ##".......A...."""..T.........##   h 00000000000000000000000000000000
 28  ##""..........."""..T.........##   h 00000000000000000000000000000000
 29  ##""""""".....""""""T.........##   h 00000000000000000000000000000000
 30  ####################..........##   h 00000000000000000000000000000000
 31  ####################..........##   h 00000000000000000000000000000000
```

## Rules the tests hold

- Both grass bands and Alice's scene are mandatory. Tristan (top of the steps) and Logan (north end of the bridge) can't be walked
  around; Natalie and the terrace are optional.
- The three trainers field six different species, none of which live in the grass here or on a neighbouring route.
- The trail never touches encounter grass, a hop, water or a blocked tile, here or in the neighbouring chunks.
- Collision height matches the drawn ground at every walkable tile. Hop rows slope, so a hop glides down.
- Sandgem's and Jubilife's chunks gain only the trail's last tiles. Area texture set 006 is append-only.

## Working on it

```
python3 tools/route_202/r202_v3_textures.py    # only when the textures change
python3 tools/route_202/build_route_202.py
python3 tools/route_202/test_route_202.py      # no game build needed
python3 tools/route_202/playtest.py            # live walk, all five lesson rows, every hop
```

Any builder that rewrites map_data_007 or replaces `r202_` pictures in texture set 006 must be followed by the first two commands.
`tools/cities/jubilife.py` lays the trail's end in map_data_015 itself, from this route's own polygons, and leaves its pictures alone.
Run `tools/cities/area_sets.py` last: the game loads the small sets it writes, not set 006.
