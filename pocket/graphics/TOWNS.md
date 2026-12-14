# Contributing a town

Start with a small local extract. OpenStreetMap (OSM) supplies the footprints,
uses, points of interest and other surveyed facts. The game generates meshes
at runtime. You can share a small recipe and instructions for obtaining its
source data. Keep the extract, generated SQLite database and imagery out of Git.

## Try a walking visit

Run these commands from `pocket/` with the graphics dependencies and the
`osmium` CLI installed. Use an extract covering the visit, including the
surrounding blocks. This example assumes downtown Birmingham, Alabama.

Save this as `local.json` and change the name and coordinates for your town.
Choose an outdoor point. Coordinates in recipes are latitude, longitude.

```json
{
  "visits": {"center": ["Birmingham", 33.5144, -86.8073]},
  "decorations": [[33.5144, -86.8073, 180, {"trim": "#ebe2c8", "planters": true}]]
}
```

```sh
osmium export town.osm.pbf -a type,id -f geojsonseq -o town.seq
python3 tools/prepare_region.py --region town.osm.pbf --output town.sqlite
python3 tools/build_town.py --places town.seq --context town.seq --details local.json --output town.json
POCKET_TOWN_PACK="$PWD/town.json" POCKET_REGION_SCENERY="$PWD/town.sqlite" make gui GUI_OUTING=local-center
```

With GDAL installed, add `--dem elevation.tif` to the last Python command
for a 129 × 129 height grid spanning 4,096 m per visit. Cover the entire
square. A visit without heights uses flat ground. The standalone visit
loads local scenery and its grid. The scenery builder includes mapped
streets, traffic paths and utilities. Route finding needs a separate routing pack. Restart after changing a pack.

## Refine a feature

The renderer uses mapped building materials, colours, roof forms and construction
dates where available. It fills in missing finishes using the local context and
a repeatable choice based on the OSM ID, with a location fallback for anonymous
footprints. For example, two houses on the same block can have different siding,
trim and doors. Cedar shakes, brick, cut stone, stucco and panel joints are drawn
procedurally up close. They require no texture pack or per-building save data.

Commercial window rows fit between the uphill grade and roof, with a solid
base on the downhill side. On houses, only exposed foundation areas receive
basement windows. New scenery builds read `basement` and
`building:levels:underground`, plus split-entry hints in `building:architecture`
or `building:style`. Older packs still get inferred split entries on some wide
postwar homes with adequate headroom. Approach the front door on foot to
open a fitted house. In homes with basements the left flight goes down. The right
leads to the main room, up a half flight in a split entry or straight ahead
in a conventional house. Return by the same side to the shared landing.

The game generates an approximate layout inside the mapped outline. In
wider homes, the bedroom and kitchen open off the living room. The den
below connects to the laundry and bathroom. Single-storey homes have a
hall bathroom. A basement gets a rear exit when the opposite wall is
parallel and the yard is within 24 cm of the lower floor at the door.
Approach either entrance on foot. The building seed selects cabinetry,
paint, headboard wallpaper and bedding.

Only the active house loads its rooms. Compact basement homes keep a
smaller two-room plan. Footprints too small or irregular to fit either
layout stay exterior-only. Apartment buildings that fit the residential
generator can have up to five furnished floors with a hall lift. Each
floor models one household. The floor count uses the available headroom.
Player-built lots use their own layout and decoration system.

Where a mapped office, commercial or retail footprint has no storefront
tenant, the game tries to fit a reception area or local shop on a clear
wall. Inferred names describe the use of the space. Residents are fictional.
Their identity comes from the front door and floor. The profile keeps up
to 256 local resident records, including workplace assignments and shared
meals. With cycling time, known residents can walk to work and back along
a loaded footpath of 6–150 m that passes within 16 m of both entrances.
Where the path is absent the schedule switches directly between interiors.

The scenery builder keeps `addr:housenumber` and `addr:street` (or
`addr:place`) from the building. For simple unnumbered footprints up to
150 m across it also accepts a single unambiguous address from enclosed
OSM nodes. Old packs still work. Rebuild the pack to include address
tags. Missing numbers get a stable **Lot** label and a short **L** on
signs. The first few nearby fitted entrances get street furniture. The
mailbox uses the front verge when clear and a porch mount on tight sites.
No personal names come from address records.

Find the object on openstreetmap.org and copy the **type and numeric ID**
from its URL. A building outline and a business inside it often have separate
IDs. Add a top-level `features` object to the recipe, for example the
Seattle Aquarium accent in [sound-details.json](assets/sound-details.json).

```json
{"features": {"way/1256939021": {"fins": "#b67340"}}}
```

* Homes support `siding`, `trim` and `planters`. Other buildings support
  `wall_color` and `fins`. A shop POI can supply `brand`.
* Exact keys win over circular decorations. A decoration has a radius in
  metres up to 1,800. Among overlapping circles, the last match wins.
  Local settings load after the bundled pack. Keep embellishments in the
  game recipe. Only contribute verifiable real-world facts to OSM.
* Fresh scenery builds preserve `node/…`, `way/…` and `relation/…` keys for
  buildings and places. Rebuild older databases to target individual
  features. The key seeds visual choices across minor geometry edits.
  Legacy footprints use coordinates. A split or remapped OSM object can
  change IDs, so check the upstream object when updating a pack.
* `--places` indexes named settlements, neighborhoods, dealers, repair shops
  and licensing offices. `--bounds west south east north` limits settlement
  centers from that input. `--context` adds its own centers and counts
  surveyed uses, eras, roof shapes and vegetation in 512 m cells.
  Surrounding cells provide weaker evidence. These are estimates, especially
  where surveys are sparse. Check your result at street level and from afar.

## Washington sources

The bundled summary uses a Washington OSM extract for service destinations,
Puget Sound neighborhoods and downtown samples in Olympia, Spokane, Everett,
Bellevue, Bellingham, Vancouver and Yakima. The Capitol height grid uses
[Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)
(Skadi N47W123, USGS/NASA elevation data). Existing Seattle repair shops
are loaded separately. Landmark viewpoints and a few distinctive structures
use procedural geometry. Site types and services are game interpretations.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
available under ODbL 1.0. Keep attribution and follow the license when
distributing derived databases. Reference photographs consulted for scale,
rooflines and facades include the [Washington State Capitol](https://commons.wikimedia.org/wiki/File:MK03168_Washington_State_Capitol_(Olympia).jpg),
[Capitol Hill apartments](https://commons.wikimedia.org/wiki/File:Anhalt_-_Borchert_on_Harvard.jpg)
and [Tacoma's Rialto](https://commons.wikimedia.org/wiki/File:Rialto_Theater-Tacoma.jpg).
The pack contains no copies of those photographs.
