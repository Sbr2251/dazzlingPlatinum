# Eterna Forest

The main trail climbs the west bank in two stages, crosses above the middle
waterfall, then descends to the river and winds north to Route 205. Either
Cut tree at the lower bridge opens a shorter crossing. The three northern
Cut trees guard the Old Chateau independently. The river is scenery. The
existing forest encounter table applies in tall grass.

## Rebuild

Use Python 3.10+ with NumPy and Pillow. Run from the repository root.

```sh
python3 tools/eterna_forest/build.py --write
python3 tools/eterna_forest/build.py --check --preview /tmp/eterna
```

Without `--write`, the builder only writes requested previews. It reads the
Chateau and door placements from chunk 340 and retains event definitions
from the forest's events.json. Edit `terrain.py` for the 96×96 layout,
footprints and moved event coordinates. Heights are in tiles relative to
the gates. Edit `woodland.py` for the local texture set and `build.py` for
the meshes, collision planes and checks. This targets the native port's
256 KiB per-model buffer.

The checks cover both crossings, Cut access, trainer sight lines, script
lanes, warp coordinates, floor geometry, permissions, ramp heights,
foreground tree clearance and asset registration. `--check` also compares the generated files byte for
byte with the installed assets. Previews sample the exported models,
including the Chateau, with approximated daylight. Camera views include
the forest light shafts at time zero. Check `crossing.png` for the wide
view of the lower bridge approach. Character sprites, events and other
engine effects are omitted.

## In-game review

Enter from Route 205 south with a save made outside the forest. Check
Cheryl's arrival and departure, paired battles, the stairs in both
directions, Moss Rock and the Old Chateau cutscene. Return with Cut to
check both bridges and the mansion door. Check the Arc 2 rift return at
(84, 37). Review the forest and light-shaft screenshot baselines on the
native build before updating them.
