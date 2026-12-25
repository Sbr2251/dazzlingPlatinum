# The Arc One cities

**One rule:** improve what Platinum already had. Every city keeps its layout, its landmarks and its colours. It gets better ground, cleaner detail
and one feature that belongs to it. Each addition has to pass three tests: it fits the city's theme, it matches the art beside it, and it never
hides a person, a door, a sign or the player.

| City | Feel to keep | What it gets | Feature |
|---|---|---|---|
| Jubilife | a modern city of TV, Poketch and trade | clean paving with real kerbs, properly painted crossings, the original lamps redrawn, flower beds round the fountains | a live screen on the TV station, which the Eclipse rally can use |
| Canalave | a quiet canal port with blue roofs | one stone paving, tidy canal walls with mooring posts, two small boats, flower boxes; the north harbour gets the same blue roofs and grey stone | the drawbridge, finished properly and lit at night |
| Twinleaf | a small, snowy home town | pale packed-earth paths, one kind of tree, a neater pond edge | the pond |
| Sandgem | a breezy beach town | warm sand, small waves, beach grass | the sea, noticed first |
| Floaroma | a town full of flowers | fuller beds that blend into the grass | a gatehouse door with a flower arch |
| Eterna | an old city with a legend | older stonework round the statue | the Eclipse Haven, made to look like a shelter: warm lights, a noticeboard, supply crates |

Everything is drawn onto the **original** chunks (`city_kit.Chunk`), not onto earlier rebuilds, so what the audit rejected is gone by construction.
`city_kit.py` also keeps shared texture sets and moving pictures in a fixed order, so builders can run side by side.

| Builder | Owns |
|---|---|
| `ground.py` | the shared grass, paths, trees, cliffs, sand and water pictures; Twinleaf (MAP_000) and Sandgem (MAP_007) |
| `jubilife.py` | MAP_015..018 |
| `canalave.py` | MAP_048, MAP_049 |
| `canalave_harbour.py` | MAP_681 |
| `floaroma.py` | MAP_032, MAP_033, the gatehouse's town side |
| `eterna.py` | MAP_044..046 |

Each has `--check`, which proves the shipped files match its source.
