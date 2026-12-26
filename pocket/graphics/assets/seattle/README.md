Places extracted from OpenStreetMap on 2026-11-27. © OpenStreetMap contributors, licensed under the [Open Database License](https://www.openstreetmap.org/copyright). Coordinates are WGS84. Nodes are POI markers. Way points are footprint bounding-box centers. Resolve each source at https://www.openstreetmap.org/{osm_type}/{osm_id}. A POI identifies a business or landmark, not the corners of its counter or its interior layout.

The same attribution and ODbL license apply to delivery.csv and buildings.json. Delivery coordinates follow OSM ways 8071901, 1382688147 and 13526138 in their mapped direction. The building extract covers Seattle Center, downtown and a small part of Ballard. Each record contains its source way ID as key, original height or floor-count tag and value, exterior coordinates, and triangulated roof indices. The extractor skips multipolygons and incomplete ways. Regenerate with pocket/tools/seattle_buildings.py against OSM API 0.6 map exports for bounding boxes (-122.354,47.6158,-122.3420,47.6240), (-122.343,47.600,-122.329,47.614) and (-122.395,47.6665,-122.3900,47.6698).

The seasonal flower table represents the Main Arcade farm tables described
in the Market's [flower farmer history](https://www.pikeplacemarket.org/history-behind-our-hmong-flower-farmers/).
The honey display represents [Sunny Honey Company](https://www.pikeplacemarket.org/vendor/sunny-honey-company/)
inside the main entrance. Their in-game bearings lead to reconstructed displays.

The three public DownUnder shopping levels have separate, walkable scene reconstructions.
The Market identifies [Golden Age Collectables on level 4](https://www.pikeplacemarket.org/vendor/golden-age-collectables/),
[Ruby’s opposite Sound View Café on level 5](https://www.pikeplacemarket.org/vendor/rubys-seattle-gift-gallery/),
and [Gradient Art Gallery on level 3](https://www.pikeplacemarket.org/12-gifts-for-kids-and-teens-at-pike-place-market/).
The numbered levels follow the Market directory. Room dimensions, shop fixtures,
corridor positions, stair connections, and the district map are authored for gameplay.
The [Gum Wall](https://www.pikeplacemarket.org/vendor/the-gum-wall/) scene uses brick and gum on both alley walls.
The waterfront scene uses the steps, benches, and railings visible in the
[Overlook Walk photo reference](https://waterfrontparkseattle.org/overlook-walk/).
Lumen Field and T-Mobile Park are exterior skyline models.
The bakery and coffee counters reference [Piroshky Piroshky](https://www.pikeplacemarket.org/vendor/piroshky-piroshky/)
and the [1912 Pike Place Starbucks storefront](https://www.seattle.gov/documents/departments/neighborhoods/historicpreservation/historicdistricts/pikeplacemarket/meetingdocuments/2024/mhc082824starbuckspp.pdf).

The Belltown and waterfront infill uses OSM API map extracts for
(-122.354,47.6135,-122.34,47.617) and (-122.350,47.600,-122.339,47.614).
The same ODbL attribution applies to streets.json. The keys are OSM way IDs.
The street extractor accepts the Seattle Center, downtown, infill and waterfront
exports with `pocket/tools/seattle_buildings.py --streets`. It retains named
surface streets in the walking district and flags mapped crossing nodes.
Widths, paint, terminal approaches and sign placement are game scenery.
The accelerated ferry services follow the OSM paths in ferry-routes.json, © OpenStreetMap contributors (ODbL). Runway
thresholds and widths come from the [OurAirports public-domain runway dataset](https://ourairports.com/data/).

The same ODbL credit applies to tacoma-streets.json. It contains named drivable ways from the OSM API 0.6 map export for (-122.447,47.249,-122.436,47.257), including the complete returned ways. The same map export supplied 99 height- or floor-tagged Tacoma building footprints in buildings.json using the existing building extractor. Dock Street way 687454686 supplies the illustrated Tacoma delivery route.

The southbound Seattle–Tacoma driving corridor uses OpenStreetMap geometry
routed by the FOSSGIS OSRM car service on 2026-11-28. The extract keeps the
street names and full WGS84 centerline from First Avenue to Dock Street via
I-5. Widths, painted lane lines, rental stand and patrol encounter are game
reconstructions. Bridge and interchange deck heights are not surveyed.
[Route source](https://routing.openstreetmap.de/routed-car/route/v1/driving/-122.3400015,47.6088449;-122.4347,47.2459?geometries=geojson&overview=full&steps=true)

The SoDo and Beacon Hill freeway scenery uses two additional OSM API extracts
(-122.336,47.584,-122.314,47.604 and -122.327,47.563,-122.312,47.585).
They add 320 height- or level-tagged buildings, 1,280 mapped trees, and nine
woodland outlines. The same extracts supply 19 tagged bridge ways crossing
the southbound route, including Yesler Way, South Holgate Street and the
West Seattle Bridge. Deck heights, parapets and supports are reconstructed. Tree heights, crowns and tree positions inside woods are generated.

The green siren on the modeled takeaway cups uses the Starbucks mark from
[Simple Icons 13.0.0](https://cdn.jsdelivr.net/npm/simple-icons@13.0.0/icons/starbucks.svg).
Starbucks owns the mark. Counter layouts and baked goods are visual reconstructions.
[Piroshky Piroshky at Pike Place Market](https://www.pikeplacemarket.org/vendor/piroshky-piroshky/)

The Main Arcade includes reconstructed displays for
[Sosio’s Produce](https://www.pikeplacemarket.org/vendor/sosios-produce/),
[Pure Food Fish](https://www.pikeplacemarket.org/vendor/pure-food-fish/) and
[MarketSpice](https://www.pikeplacemarket.org/vendor/market-spice/).
Sosio’s directory entry places it north of Lowell’s and next to Chukar Cherries.
The game compresses the walk between bays. The display stock, counter dimensions
and sign positions are visual estimates based on market photographs.

The arcade surface texture packs four grayscale channels from Poly Haven's
CC0 photographs, resized to 512 pixels per side and contrast-normalized.
In RGBA order the sources are [Oak Wood Planks](https://polyhaven.com/a/oak_wood_planks),
[Terracotta Floor Tiles](https://polyhaven.com/a/terracotta_floor_tiles),
[Red Brick Pavers](https://polyhaven.com/a/red_brick_pavers) and
[Plastered Wall](https://polyhaven.com/a/plastered_wall). The GPU repeats
each channel independently and tints it with the scene material color.

The freeway.json extract contains OpenStreetMap motorway and ramp geometry,
lane counts, posted speed limits and numbered junctions along the Seattle–Tacoma
drive. The northbound route follows OSRM routing over OpenStreetMap. Road data
© OpenStreetMap contributors, distributed under the Open Database License 1.0.

The sports coupe is an exterior-only, simplified adaptation of Eric Chadwick’s
[Car Concept](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/CarConcept),
© 2024 Darmstadt Graphics Group GmbH, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original model was
created by Unity Fan. The adaptation omits the original logo textures, clusters
vertices, and replaces glTF materials with runtime paint, glass and lamp colors.
The bake straightens the posed front wheels and centers each assembly on the
shared rolling axis used by the renderer.
Run pocket/tools/bake_coupe.py with the upstream CarConcept.glb and an output
path. Source SHA-256 is c272098089d78c5cd9fd9f24ff50ee8acf8d932c55f2d55fc10adb6c8998966b.

Passenger railway alignments and stop sequences in rail.json are extracts from
the [Sound Transit GTFS feed](https://www.soundtransit.org/GTFS-rail/40_gtfs.zip)
and the [Amtrak GTFS feed](https://content.amtrak.com/content/gtfs/GTFS.zip).
Rides use simulated running and dwell times. Platform designs, terminal cranes,
ships and landmark architecture are reconstructions. Sea-Tac runway thresholds
and widths come from the public-domain [OurAirports runway data](https://ourairports.com/data/).

park-trees.json contains 469 Seattle Parks and Recreation inventory positions
in the downtown/Seattle Center area. Source is the City of Seattle's
[SPR Tree View](https://data.seattle.gov/dataset/SPR-Tree-View/c7dn-wzzd),
queried in WGS84 within (-122.36, 47.59, -122.326, 47.625).
Tree crowns and ground cover are procedurally reconstructed.

The bundled neighborhoods.sqlite is an offline corridor extract from the
[Geofabrik Washington OpenStreetMap download](https://download.geofabrik.de/north-america/us/washington.html),
© OpenStreetMap contributors, ODbL 1.0. It covers 512-metre cells along the
drive and passenger rail routes and adjacent cells. Buildings use mapped
outlines, measured or level-derived heights where tagged, and a 7.5-metre
fallback height. The runtime loads the surrounding nine cells. The optional
full regional database can be selected with POCKET_REGION_SCENERY or installed
as puget-sound-scenery.sqlite in the rainier-walk application data directory.

To build the larger pack from a Washington OSM PBF, use Osmium extract with
bounds -123.30,46.70,-121.50,48.15, filter w/building, n/shop, n/amenity,
n/tourism and n/natural=tree, then use osmium export -f geojsonseq. Run
pocket/tools/bake_region.py with a new database path followed by the sequence.

piers.json contains 160 mapped pier deck outlines on the Seattle and Tacoma
waterfronts from the same Geofabrik OSM extract. To regenerate it, select ways
tagged man_made=pier with osmium tags-filter, export as geojsonseq, and pipe
the sequence through pocket/tools/bake_piers.py. Deck elevations and materials
are approximations. Open-line docks have no measured outline and are omitted.

For an alternative pack, export Overture's building and place layers for the
same bounding box using overturemaps-py with GeoJSON sequence output. Pass the
files separately to bake_region.py with --overture-buildings and --overture-places.
This imports footprints with missing height or subtype and named POIs without
a category. Choose one footprint source for an area to avoid overlapping meshes.
Keep the attribution and licenses for the selected Overture release with its pack.

From the checkout, run `make regional-scenery` to prepare the full regional
pack. Desktop `make gui EXTRA="--outing sports-car"` and Termux
`make mobile EXTRA="--outing sports-car"` install it automatically if missing.
The first run downloads the Washington Geofabrik extract (about 350 MiB), clips
it with osmium-tool, and installs the indexed database (about 471 MiB for the tested version 22 extract) in
the Pocket data directory. Allow 1 GiB of temporary free space. Later launches
reuse the installed pack offline, including after a Git update. Default installations upgrade to the current format on launch. An explicitly selected `POCKET_REGION_SCENERY` file stays under user control. New installations
retain the clipped source under `$XDG_CACHE_HOME/pocket/rainier-walk`
(default `~/.cache/pocket/rainier-walk`) for offline rebuilds. Older installs
need one download on their first explicit upgrade if that cache is missing. macOS uses Homebrew for osmium-tool and
Termux uses pkg. On Linux install osmium-tool with your package manager.
Use REGIONAL_SCENERY=bundled to skip preparation when traveling offline.

Regional pack version 6 pages drivable OSM streets, including residential and service roads, from the clipped Puget Sound extract. It adds directed local traffic routes, mapped signals, parking garages, individual trees, and woodland canopy. Roads and traffic load around the viewer from the installed SQLite database. The tested extract contained 532,191 additional road ways and 87,493 traffic ways. Counts change with the source snapshot. Individual trees come from OSM `natural=tree` nodes. Forest stands use sparse canopy positions inside `natural=wood` and `landuse=forest` polygons, respecting interior clearings. In flight, simplified crowns extend woodland into the outer road tiles.

The auto shop inventory uses named OpenStreetMap repair businesses (© OpenStreetMap contributors, ODbL). In a car, select **Auto shop** for the nearest shop or press **M** to browse destinations. Stop within 35 metres of the marked street frontage to repair, repaint, or tune the vehicle.

While driving, **H** sounds the horn. In a patrol vehicle, **J** toggles the lights and siren. With the siren on, **K** directs a vehicle ahead traveling in the same direction to pull over. Press **K** again to release it. The corresponding controller inputs are left-stick click, X, and Y.

Locality labels use nearby OpenStreetMap place nodes. The coordinates show the player’s projected world position in decimal degrees.

Version 7 keeps business and amenity types on nearby Places destinations. The regional import reads named OSM shop, amenity, tourism, craft, leisure, and office nodes and areas, including multipolygons. Street-level scenery uses the tagged businesses inside a building footprint to select its storefronts. Cafés and markets have awnings, pharmacies have a cross, hotels have an entry canopy, and garages have a roll-up door. Signs use the mapped names.

When `make regional-scenery` builds a Puget Sound pack, it fetches geometry, side and capacity for wholly unrestricted Seattle curb faces from the [SDOT Blockface inventory](https://www.arcgis.com/home/item.html?id=b35fb25c8c93425980705474b5e82815). Subsequent bakes reuse `$XDG_CACHE_HOME/pocket/rainier-walk/unrestricted-curbs.zlib` (the cache root defaults to `~/.cache`). To refresh that input for a future bake, run `python3 pocket/tools/seattle_curbs.py`. The resulting parking slots are stored in the scenery database. An installed version 23 pack already contains them. Regional preparation matches these curbs to ground-level roads, respects explicit OSM parking controls and leaves clearance for buildings, sidewalks, crossings, hydrants and driveway entrances. Outside the city inventory, the bake uses mapped OSM parking. Side-by-side stalls use vehicle footprints for spacing. The desktop can select up to 48 nearby parked cars within the shared scene actor budget.

Version 8 keeps mapped house types, roof shapes, and construction dates when supplied. Small unclassified building footprints in mapped residential land use can receive generated house exteriors. Street-level windows and doors page with the neighborhood, while flight keeps the lower-detail shells. Small mapped gardens use their OSM outlines. County parcel boundaries and assessor records are outside this pack.

Version 22 retains mapped building and roof colors and industrial use. Houses use mapped outlines, regional siding and sheltered entries. Warehouses use metal cladding and loading bays. Public paths near mapped destinations receive additional foot traffic. Surface lots and explicitly permitted parallel curbs supply parked cars, subject to mapped restrictions and the local actor budget.

On foot, approach a regional storefront to open its entrance when the footprint has space for the room. Walk through the doorway to enter or leave. The windows look onto the same street, with its live vehicles and occasional pedestrians. One furnished room is resident at a time. Authored landmarks, buildings with courtyards, and frontages without sufficient depth retain their existing exteriors.

Version 9 includes separately mapped ground-level sidewalks, side-specific sidewalk tags on streets, and mapped tree rows. The importer spaces trees along each row and preserves leaf type and leaf cycle where supplied. Use **Pause** while driving or flying, or **Camp & Sky** while hiking, to change the weather and season. Deciduous trees change color in autumn and expose their branches in winter.


Under **Explore → Ferries**, choose a crossing to preview on foot. At a terminal, use the destination button while driving, cycling or walking to board with your current vehicle. Vehicle ferries run between Colman Dock and Bremerton or Bainbridge, between north Vashon and Fauntleroy or Southworth, and between Tahlequah and Point Defiance. Pier 50 serves the passenger-only Bremerton Fast Ferry and Vashon Water Taxi. Both take bicycles.

Use the walking controls to explore the moving deck. **Next dock** skips the remainder of the crossing. In a motor vehicle, select the destination and drive up the striped ramp until the crossing begins, or select **Board now**. At the destination, select **Ashore** to return to the driving seat and drive down the ramp to the street. Walkers and cyclists can go ashore directly. Crossings run on accelerated game time with a fifteen-second layover. The double-ended vehicle ferry and the passenger catamaran are game models.

On the double-ended car ferries, the aft port staircase with yellow tread edges leads from the parked vehicles to the passenger cabin. Follow the center aisle past the window booths and individual chairs to reach the galley. Select **Sit down** near a seat or press controller **A**. Use **Stand up** or **A** to return to the aisle, then take the same stairs back to the car deck.

The car ferry exteriors are original procedural interpretations of the Jumbo Mark II,
Jumbo, Issaquah and Kwa-di Tabil classes. Hull dimensions and exterior profiles
follow the [WSDOT Ferries Division Fleet Guide](https://wsdot.wa.gov/sites/default/files/2026-01/WSF-FleetGuide-December2025.pdf).
Route assignments are illustrative. The passenger-only routes use a shared catamaran.

[Compare the ferry profiles at the same scale](../../../../docs/assets/screenshots/washington-ferry-models.jpg),
[view the Bainbridge exterior](../../../../docs/assets/screenshots/bainbridge-ferry-exterior.jpg),
or [browse the road vehicle models](../../../../docs/assets/screenshots/puget-sound-vehicle-models.jpg).

Traffic uses U.S. household vehicle shares from the [2022 National Household
Travel Survey, Table 6-4](https://nhts.ornl.gov/media/2022/pub/2022_NHTS_Summary_Travel_Trends.pdf).
Cars account for 44.6%, SUVs 30.2%, pickups 16.1%, vans 4.7% and motorcycles
or mopeds 2.9%. The game normalizes these represented classes and uses authored
weights within each class. Moving traffic adds a separate service vehicle mix.
These nationwide ownership figures serve as a proxy for Puget Sound traffic.

The 8-metre game shoreline and the 32-metre coastal-site builder mask cover the Sound and inland water in Island,
King, Kitsap, Mason, Pierce, Snohomish and Thurston counties. Both use the U.S.
Census Bureau's [2024 TIGER/Line area hydrography](https://www2.census.gov/geo/tiger/TIGER2024/AREAWATER/).
Run `pocket/tools/bake_sound_water.py COUNTY_ZIPS water-contours.zlib --contours`
to regenerate the game shoreline. Name each county ZIP by its three-digit code.
The shipped contour atlas has SHA-256 `10dbd4604a259daae5b061005d64e4d6eecae01c07a2ad1202a5d49e85d8791c`.
Uniform areas share entries in the lookup texture. Mixed tiles retain the tidal
and inland contours. For the coastal-site builder, use `water.mask.zlib` as
the output and omit `--contours`.

The game alignment in port-rail.json derives from OpenStreetMap contributors
(ODbL). Filter the regional extract with osmium tags-filter for w/railway=rail,
export it as GeoJSONSeq, and pipe it through pocket/tools/bake_port_tracks.py.
The Seattle and Tacoma freight movements and dispatch intervals are illustrative.

The facility positions and example moorings in coastal-sites.json derive from
OpenStreetMap contributors (ODbL). Export regional nwr/leisure=marina,
nwr/aeroway=helipad, and nwr/amenity=hospital,police as one osmium GeoJSONSeq
file and w/man_made=pier as another. Run pocket/tools/bake_coastal_sites.py with
those two files and water.mask.zlib. Marina boats occupy illustrative berths
along mapped piers. Vessel types and helipad markings are game artwork.

### Recreation and scenic highways

Explore → Neighborhood visits opens the UW Quad, Agua Verde Paddle Club, the
Ballard Locks, several troll sculptures, the game-day plaza and Jefferson Park
practice golf. In golf, face the flag, tap **Backswing**, then **Strike** as
the power rises. Walk to the ball for the next stroke. The wedge and putter
buttons switch clubs. Agua Verde has a **Rent kayak** action by the launch.

`make gui EXTRA="--outing olympic-drive"` prepares an optional offline scenery
pack on its first run. `make scenic-highways` installs it separately. Set
`WASHINGTON_PBF=/path/to/washington.osm.pbf` on either command to reuse a
Washington extract. The builder uses the Washington extract from Geofabrik
(© OpenStreetMap contributors, ODbL) and Mapzen Terrarium elevation tiles.
It installs scenic-highways.sqlite next to the default regional pack. The
renderer reads local road segments and elevation tiles as the player moves.
The mountain outing starts on SR 410 near Greenwater. The Olympic outing
starts on US 101 near Hama Hama on Hood Canal.

The offline rail board repeats regular service from the week of November 30,
2026, derived from the Sound Transit and Amtrak GTFS feeds linked above.
Boarding at a station skips the wait for the next modeled trip. The original
Explore rail outings remain available for immediate rides. Airline departures
and summer cruise sailings follow illustrative local schedules. Holiday
exceptions and live delays are outside this timetable.

The street-lanes.json supplement records mapped lane counts and one-way status by way ID for the bundled Seattle and Tacoma streets. The street-furniture.json.gz yard fixtures include mapped switch locations, poles, lamps and bollards. Both extracts are © OpenStreetMap contributors, ODbL 1.0.


Freight container dimensions and end hardware follow the [40-foot standard container drawing](https://www.americanconex.com/wp-content/uploads/2025/06/40FT-STANDARD-SHIPPING-CONTAINER-AMERICAN-CONEX.pdf).
The locomotive is a generic North American wide-nose diesel with three axles per truck. Its radiator, cab and hood use [BNSF road locomotives](https://m.bnsf.com/news-media/railtalk/heritage/bnsf-america-250-locomotives.html) as visual references. The geometry, paint and steel textures are procedural.

The Lake Washington overview uses USGS 3DEP 1/3 arc-second bare-earth elevations, sampled at the existing Sound mesh vertices and rounded to metres. The compressed grid is stored south-first. Regenerate it with `python3 pocket/tools/bake_lake_overview.py /path/to/sound-medium.vrt` using Python with GDAL. [USGS 3DEP elevation products](https://www.usgs.gov/3d-elevation-program/about-3dep-products-services)

The Seattle–Tacoma lowland overview uses the same USGS 3DEP product. The game replaces the regional triangles in this rectangle with a fixed grid at approximately 208 m spacing. It matches the regional surface around the perimeter. The locally prepared samples are rounded to metres, south-first, signed little-endian 16-bit. Regenerate them with `python3 pocket/tools/bake_lake_overview.py /path/to/sound-medium.vrt --lowlands`.

The optional locally generated Seattle–Tacoma mesh uses the same USGS 3DEP survey and perimeter. It stores heights in decimetres. The bake fits triangles to the terrain, then adds survey vertices where the fitted surface differs from measured ground at mapped roads, building centres and bridge approaches. On steep ground the bake also fits pairs of shoulder vertices to the surveyed road centre and limits the cross-slope. It prioritizes the largest height errors across mapped pavement within a 4,800-station budget. The final grading pass samples each supplied ground road at intervals of up to 4 m. It fits both sides of the pavement and three paths along it, using the surveyed center elevation and sustained uphill or downhill grade. It adds a center and four shoulder corners at the highest-error sections, reserving some of its vertex budget for adjacent roads on different levels. Nearby roads share the fit and the adjustment fades into the surrounding ground. The bundled road lines and version 23 regional scenery database supply the OpenStreetMap locations (© OpenStreetMap contributors, ODbL). Regenerate it with `python3 pocket/tools/bake_lowland_mesh.py /path/to/sound-medium.vrt --scenery /path/to/puget-sound-scenery.sqlite` using GDAL, NumPy and SciPy.
