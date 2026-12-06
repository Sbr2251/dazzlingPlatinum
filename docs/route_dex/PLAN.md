# Route Dex (Legends Z-A style route checklist)

Owner decisions (2026-12-05):
- Tiles: dark = never encountered (not seen in Pokedex); hollow = seen in Pokedex, not on this route;
  filled = wild encounter on this route. Only wild encounters count.
- Listed species: land (day/night slots get a sun/moon mark), GBA-slot species (normal tiles), surf, rods.
  Swarm and Poke Radar species are not listed. 100% badge when every tile is filled.
- Progress is stored in the save (exports/imports/save switcher carry it).
- UI (option A): route-entry animation under the map-name sign (~3 s, first visit and when the count
  changed); Town Map shows a route's card under the cursor (unvisited routes show "???"), L/R jump
  between visited routes; a new start-menu entry ROUTES opens the Town Map on the current route.
- Art: authentic Platinum party icons (dark silhouette / outline / full colour), Platinum window style.
  Mocks: https://pxl.cl/vRh6F (entry), https://pxl.cl/vRh81 (card + 100% badge; ignore its bonus row).

Team:
- R1 backend: generated route table, save block, visited + encounter hooks, headless inspect, tests.
- R2 card renderer + route-entry animation.
- R3 Town Map integration + start-menu ROUTES entry (uses R2's card renderer).
Contract: include/route_dex.h (backend API).
