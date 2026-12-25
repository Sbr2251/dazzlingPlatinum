# Valley Windworks

**One idea:** clean white wind power standing over an old river valley, and you climb towards the hum.

- **Outside** follows Icirrus City (Black 2): a river, boardwalks over a marsh, grassy terraces with rounded edges, a steel footbridge, and the
  station at the top. White modern turbines stand at different heights and are mirrored in still water.
- **Inside** follows Skyla's Mistralton Gym (Black 2): a dark hangar, mesh floors with machinery turning underneath, corrugated walls, trusses,
  amber lamps and hazard stripes. One great turbine lies flat in a round pit; catwalks cross over it at two heights; a control room looks down on it.
- The station keeps what makes it Valley Windworks: white walls, red brick panels, a yellow band, a dome.
- Every model and texture is our own. Nothing is copied out of Black 2; its look is only studied.

`plan.py` holds every place and height. `kit.py` holds the textures packer, the mesh that models are drawn on, and a quick preview.

| File | What it makes |
|---|---|
| `outside_land.py`, `build_outside.py` | the four outside chunks, collision, textures added to `map_texture_set_008` |
| `inside_rooms.py`, `build_inside.py` | MAP_305, its own area data and texture set |
| `station.py` | the power station's outside |
| `turbines.py` | wind turbines (props 439 and 440), their turning, their reflections, bridges and boardwalks |
| `machines.py` | the great turbine in the pit, generators, consoles, walls, trusses |
| `wetland.py` | water, reeds, lilies, flowers, rocks and trees for the marsh and terraces |

Build: `~/.venvs/desmume/bin/python tools/valley_windworks/build_outside.py` (or `build_inside.py`), with `--blockout` for plain shapes only,
`--print` for a map, and `--check` to prove the shipped files match this source.
