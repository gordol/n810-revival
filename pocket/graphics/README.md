# Build and run the graphical desktop

Pocket has a graphical frontend for Mac/Linux and a managed framebuffer frontend
for the N810. Both use the same desktop and applications.

## On the N810

Follow [Set up an N810](../../docs/start.md), then
[Start the GPU desktop](../../docs/how-to/run-n810-gpu.md).

## On Mac or Linux

Install Python 3.11 or newer, Make, a C compiler, Python development headers,
SDL2 and OpenGL development libraries.

On macOS, install Homebrew and the Xcode Command Line Tools. From the
repository root or `pocket/`, run:

```sh
make explore
```

This prepares the Sound, Hoh and Rainier terrain, reuses cached terrain on later
runs, and opens Rainier Walk. Choose **Explore** in the app for flights, ferries
and other outings. Use `make gui` to open the full desktop. Both commands set up
SDL2 and a local Python environment on the Mac. Apple Silicon uses the GPU for
map and background effects by default. The 3D scene uses OpenGL.

### A first outing with a friend

On a fresh profile, let the camera descend into Ohanapecosh. Choose a
walker with the arrows and **Start walk**. Walking during the descent skips
it. **Explore → Pocket field radio** lets you change walkers in the valley.

* Choose **Walk to base camp**. At camp, open the radio again to meet
  Rowan or Jules. Choose **Camp supplies** to walk to a missing item.
  Use the nearby **Gather** buttons and **Build camp** when you have all
  three. The same actions are available by radio when you are close.
  Rowan lends a tent and stove, and Jules highlights a route to the top
  in pink during a climb. **Rescue to base camp** returns you to the clearing.
* On foot, open **Explore → Pocket field radio → Fieldcraft**. Face
  level, dry ground four metres ahead and **Mark a clearing**. Outside
  the city you can **Scout for level ground** and walk there first.
  The career keeps up to 32 sites across maps. Offline packs use their
  geographic bounds as the save key. **Return to clearing** shows the
  nearest bearing and walks a checked leg. Go around obstacles on foot.
  **Dismantle clearing** removes an idle site. Resetting world edits
  also removes camps.
  * Invite Rowan or Jules, gather poles, make a hatchet, then build a
    lean-to. **Begin three-day trip** with a friend or solo. Reopen
    Fieldcraft to follow prints, inspect feeding sign and stand still
    facing the animal. Each day you can instead patch the roof or
    tend the nursery. Cook at camp with a packed ration or share food
    from home. Sleep to advance the field day. Survey, stewardship and
    mixed trips have separate completion marks. **End trip** keeps the
    shelter. The other Expeditions are available again after the trip.
  * Make a digging stick to dig a planting bed. Saplings mature in
    three field days. Cut your own trees and replant the stumps. A
    rack dries split wood overnight. Craft three times to unlock a
    saw for better timber yield and home benches, shelves and planters.
    Nursery care and greenhouse harvests both build growing skill.
    At level two you can sow saved seed and harvest an extra greenhouse
    tomato. Tomatoes take two field days. Greens and potatoes need two
    and three watered nights respectively. In Fieldcraft, water the bed
    yourself or ask a friend before resting. Local rain also waters it.
    Dry nights pause growth. Alternate greens and potatoes for a fourth
    serving at harvest. Produce goes into your kitchen. The home farm uses
    real time. Tracking practice shortens the observation time.
  * These are simulated signs, wildlife and growth rates. A planting
    bed changes the campsite mesh. It does not excavate the elevation
    map or remove trees from the source survey.
* **Pocket field radio → Homestead** appears near a marked clearing.
  Build a cedar shelter, hatchet, digging stick and frame saw in Fieldcraft.
  Plant a woodlot and rest three nights. Dig twice, or backfill to undo
  the cut. Walk to a mature fir, fell it and bring the two lengths back
  separately. Unload at the sawbuck and mill each length into four planks.
  The footings through the joinery bench cost 24 planks in total.
  Walk inside the finished workshop with two spare planks to make furniture
  for home. Replant stumps to keep building.
  * Invite a friend in Fieldcraft and choose **Ask friend** in Homestead.
    Stay within 25 m. Stopping a shift or reloading leaves unfinished loads
    at the stump. Completed work and your own carried log survive a reload.
  * Excavations change the visible ground and walking height at the site.
    The cabin replaces the shelter. Dismantling removes the whole site.
* **Pocket field radio → Expeditions** tracks one optional solo outing at
  a time. Reopen it for directions and actions. **End trip** keeps your
  completed log. The two valley trips start with a shelter at base camp.
  * **Three knocks** follows clues along the berry trail. Face the figure
    for three uninterrupted seconds, then return to camp. File the survey
    for a one-time payment and follow up on **Pause → Scanner → 03** near
    a mapped walking path in town. Keeping the location private instead
    earns an invitation from Rowan when you are hiking alone.
  * **Walk out** gives you two portions at the berry patch. **Eat berries**
    restores up to 50 supply points per portion. Rain and snow increase
    supply use per metre. At the ridge, call for a lift or hike back to
    camp. Running out ends the challenge. You can keep exploring.
  * **Sea to summit** checks in at Tacoma’s Ruston waterfront, then the
    Paradise meadows. On arrival, reopen **Expeditions → Follow summit
    trail**, then **Climb final pitch** and use **Grip** to raise the flag.
    The separate Rainier outing still supports **Climb summit ice**.
  * **Sound to desert** checks in at the Seattle ferry terminal, Snoqualmie
    Pass and Vantage in order. Land at Vantage to check in if flying.
  * For either regional trip, start outside on the Seattle map
    (`make -C pocket gui GUI_OUTING=market` from the repository root).
    Reopen **Expeditions → Fly to …** to ride a helicopter through the
    remaining stops with accelerated cruise. Allow time for terrain
    downloads beyond the Sound. **Take over** gives you manual control.
    Summit checkpoints work offline with installed terrain. To replace
    the coarse trail with linked mapped paths, run
    `python3 pocket/tools/prepare_summit_trail.py` with osmium and a
    Washington extract (`WASHINGTON_PBF`). Trail data ©
    [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
    under ODbL. Use the route only in the game.
  * **Night watch** starts in Ohanapecosh. Reopen **Expeditions** to walk
    to supplies, gather them, build camp, filter water at the trout bank
    and pick berries or keep a brook trout. Stay by the stove for six
    seconds while supper cooks. Rain soaks you and burns through logs
    faster. Rest in the tent, drink from the flask and douse the fire
    before setting out. Low warmth, energy or hydration slows your walk.
    Choose the fox clearing or otter bank at dusk. Walk quietly, stand
    still within five metres of the lookout for two seconds, then use
    **Camera** to photograph the animal. Return to camp for the other
    patrol or **Sleep until dawn** to file your photos. Each of the three
    outcomes pays once. Filing both photos solo earns a hiking invitation.
    The outing advances the light for supper and patrols, then returns
    to the usual time of day.
  * **Forest field notes** is a binocular survey. In each forest use
    **Pocket field radio → Investigate the eight-arm rumour** or find the
    low branch yourself. Stand within nine metres, raise **Binoculars**
    and hold the tree octopus in focus for two seconds. Lower them to
    see the next destination. Visit the forests in either order using
    **Explore → On foot → Hoh Rain Forest walk** and **Explore → Return
    to Ohanapecosh**. Each observation saves separately. Choose
    **Expeditions → File field notes** for a one-time wildlife survey payment.
* **Pocket field radio → Investigate the eight-arm rumour** guides you to
  a [fictional tree octopus](https://zapatopi.net/treeoctopus/) in the
  Ohanapecosh valley or Hoh Rain Forest (`make -C pocket gui GUI_OUTING=hoh`).
  Look up and wait for the camouflage to change. Check the guidebook
  after visiting both forests.
* In a manually piloted helicopter, hover above land within four metres
  at less than 5 m/s in winter, snowfall or above 2,700 m. **Drop skis**
  and **Drop board** carry your motion into the descent. Use **Jump**
  when grounded.
* **Explore → Trail and leisure rides** includes an ATV, dirt bike and dune buggy.
* Choose **Map**, tap a waypoint and choose **Walk here**. The valley
  guide prefers surveyed trails and checks the slope and river on the
  way. If it cannot find a dry route, choose a closer point on your bank.
* To leave the valley right away, choose **Request airlift to Thun Field**
  on the radio. The guide walks you to the pickup clearing if necessary.
  The helicopter lifts you above the trees, crosses the Sound region
  on a compressed clock and drops you at the airfield on foot. Use
  **View** (0 or controller A) in flight. Enter, controller B or the top
  right button cancels the approach walk or skips the flight once boarding
  begins. If the stream blocks your route, try **Rescue to base camp**
  before requesting the lift.
* In town, use the radio for fast travel to Pike Place or Thun Field or
  to see the transit departure board. With the offline road router and
  a pack covering both ends, choose **Taxi** for a ride through traffic.
  Use **Skip ride** to finish early or if the driver gets stuck. Taxi
  pickup and drop-off use nearby roads within 300 m of each stop.
* Walk to the edge of the survey to continue on the regional map, or
  choose **Explore → Ohanapecosh regional trails**. There is a loading
  transition. **Return to Ohanapecosh** preserves your location within
  the survey. LAN parties stay on the original valley map.
* Bring a tent, camp stove and trail mix from **Outdoor supplies**. On
  foot, face a flat clearing off the street. Use the field radio to pitch
  one tent, have supper nearby and pack the tent before moving camp.
  In Open mode you can pitch a tent without buying one.
* At the regional tent press **E**, or choose **Camp kitchen** on the
  field radio. A fire takes one dry firewood in Career mode. Put it out
  before packing. Cook on the fire, use a stove or make a cold sandwich.
  Invite a friend and choose **Ask Rowan to cook** or **Ask Jules to cook**.
  Stay nearby until they finish. Share a portion and eat the other.
  Building the valley camp with a friend for the first time gives you
  berry pancake ingredients. Open **Camp kitchen** by radio there too.

### At home and in town

* At a hardware or paint store, open **Home & garden** at the counter
  or press **E** beside the shelves in a larger store. Aisle 01 has
  paint and wallpaper. Aisle 02 has tile, flooring and home furnishings.
  Review the cart and pay before leaving.
* At home press **E → Decorate** and select a room and surface. The
  bedroom and bathroom appear after the room upgrade. Face the surface
  before opening the menu to preview a design. Back cancels the preview.
  Choose **Wall paint** and **Ceiling** separately. Try Marsh flight
  over Ink blue or Gilded fan over Deep plum or Oxheart crimson.
  Under **Walls**, **Accent** papers just the fireplace, headboard or
  vanity wall. Try Hollyhocks with Tidepool paint. Repainting leaves
  the accent in place. **Remove accent** reveals the paint underneath.
  **All walls** replaces the room finish. Switching from all walls
  to a matching accent needs no extra kit.
  DIY normally uses one kit per surface. Hiring also costs $95 for
  walls, $125 for a ceiling or $185 for flooring. Open mode waives both
  costs. Selecting **Original** restores the original finish.
* Check **Pause → Career → Construction** near garages, dealerships,
  hardware stores and garden centers. Inspect the damage at the client,
  pick up the matching kit at the marked supplier, return for installation,
  then check the work and invoice. Work timers run during play.

* Press **E** in a finished house. Under **Neighbors**, invite a visitor,
  share a meal or give flowers. Invite friends again by radio. Friendships
  persist between sessions. Current invitations end when you quit.
* Friends follow on foot and sit beside you in cars with a cabin. Look
  right with the right stick to see them. With sound on, stand near your
  friend and choose **Talk with** on the radio. The optional local speech
  and dialogue models add **Remember?** and **Next trip?**. Each friend
  remembers their own outings, including drives and climbing practice.
  **Next trip?** puts a playable invitation on the radio. End the chat
  and open the radio to accept it.
* While exploring alone on foot, look for invitations from friends you've
  spent time with. Choose **Join** or **Maybe later** on the radio. Rowan
  likes trail walks and camping. Jules suggests climbing practice.
* Practice climbing with a visitor, or choose **Climb the wall** at a
  mapped indoor climbing center. Newly prepared scenery recognizes
  OpenStreetMap sports and fitness centers tagged `sport=climbing`.
  Move left or right and press A to reach a hold in the next row. Down
  undoes a move. You can also tap a hold or the row below you.
* At a grocery or fuel counter, choose **Shop with cart**. Try **Supper
  job** for a shopping list. Add starred ingredients and use **Cart →
  Pay** before leaving. **Push cart** returns to the floor. In larger
  stores, aim at an item and press **G** or **Y** on a controller, or tap
  **Take**. **E** or controller **A** still opens the department. Tap the
  subtotal to remove goods. Pay at an open lane or self checkout near the
  entrance. Indoor shopping uses first person. At home, cook
  in **Kitchen**, then **Serve family** to finish the job. Eating restores
  stamina. A meal has two portions.
* Nearby homes can have concrete walks, pavers or flagstones, driveways,
  carports, garages and parked vehicles where road access and grade allow.
  A stable lot seed varies porch, motion and solar lighting independently
  of lit windows. Local flight tiles use simpler paths and window geometry.
* Look for a curbside box, wall box or door slot at a fitted home. In an
  apartment block, enter on floor 1 and turn right to the shared lockers.
  **L** on a plaque means a game lot number. Press **E** at the mail point
  for the address, household directory and local jobs. You can
  also start nearby rounds in **Pause → Missions**. Jobs depend on which
  homes, businesses, planters and bins are available.
* Follow the marker and press **E** at each stop. Mail goes to mailboxes.
  Pick up parcels at a post office or participating shop, then enter the
  marked home and deliver in the hall on the indicated floor. Returns
  travel the other way. Stand by the blue bin for recycling or the dark
  bin for trash. The garden round changes with the weather. Payment
  comes after the final stop.
* **Locker transfer** starts at the left wall inside participating markets,
  fuel shops and travel centers. Deliver at the marked apartment lobby.
  Locker availability is generated. It does not describe real pickup sites.
* Press **E** at a blue **NEWS** box to buy the local paper for $1. Reopen
  it with **Tools → Local paper** during the session. Mailboxes and lobby
  lockers have a free copy. The front page reports local sightings,
  outages, projects, harvests and hiring. Choose **Help wanted** and
  select an ad for a route to the first stop. For changing forecasts,
  cycle **Pause → Weather** past Snow flurries to Auto or enter
  `weather auto`. Auto advances every 120 simulation seconds.
  Choosing a specific weather condition keeps it fixed.
  Inside participating businesses, **Ask about work** lists local shifts.
* Look for **Drone delivery** at a post office or warehouse with a home
  12–55 m away. Scan the parcel, launch outside, then aim at the porch
  marker from 3–6 m above it for one second. Recall to retry the launch.
* Detailed street views plan local activity in a separate process when
  the neighborhood, snow or shift changes. Weather and time determine
  which carriers, groundskeepers and delivery drones can appear. Some
  local vans stop for six seconds at eligible addresses. Low quality
  skips this activity. Player jobs remain available at all qualities.
* At office reception, choose **Ask about work → Browse all fields** to
  select a desk assignment in any of 23 fields. Press **E** at the assigned
  computer to clock in. A simulated hour takes 30 seconds at the desk.
  Leaving pauses the shift. Clock back in to resume. Two and four
  completed assignments raise your pay tier for that
  occupation at every office. Open mode starts at the top tier.
  These short support shifts cover the paperwork side of the job.
  Selecting an industrial truck operator assignment, for example, gives
  you dispatch work. It doesn't put you behind the wheel of a forklift.
* At restaurants, cafés, bakeries, clothing shops and general retailers,
  complete two shifts at the same location to cover a shift. One is enough
  when a friend works there and is on duty. Four unlock shift lead. Check
  the counter for progress. Each stop requires visiting a station on foot.
* Take a free three-stop **Repair class** at a fitted school or college,
  or complete a paid warehouse trainee shift. The certificate unlocks
  higher-paying robot maintenance at warehouses. Check **Pause → Career**.
  `POCKET_OPEN_MODE=1 make explore` bypasses these qualification checks.
  Open mode still needs a suitable venue and equipment.
* Visit a parcel depot or post office to sort, weigh and pack shipments.
  Press **E** at the marked part of the bench. Depots also offer sorter
  maintenance. For **Parcel driver**, park a car within 40 m of the depot,
  collect the manifest and carton, then press **E** by your car to load.
  Drive that vehicle within 32 m of the destination and deliver upstairs
  or on floor 1 as indicated. Laundry and dry cleaning counters have their
  own shifts. Nearby public paths can unlock dog walks and sidewalk cleanup.
* In a furnished neighborhood house, press **E** on the main floor to
  visit the resident. In a fitted apartment block use **E** in the entry
  hall to choose a floor. Return to floor 1 to leave.
* Check **Supper** or **Lunch run** there or in **Pause → Missions**.
  Weather, time and past visits influence the recipe. Buy the starred
  ingredients at a market or fuel shop. If the map has no grocery nearby,
  explore until one loads. In the kitchen, press **E → Kitchen** and
  select the recipe. One portion goes to the resident and you can eat
  the other. Follow the marker to **Give lunch** at their workplace,
  or **Share** in the living room when they are home. A shift change
  redirects the handoff. Current assignments end when you quit.
* Talk in the living room or at the counter with street voices on. Gifts
  of flowers and shared meals build friendship. Locals remember the last
  meal and their workplace across visits. They can work from home when
  there is no available shop. You may meet a partner, housemate, parent,
  cousin or sibling at home. After making friends, visit the living room and
  choose **Shoot hoops outside** to join your friend in the yard.
  The game needs level space clear of the road. Face the hoop and press
  **E** or **Shoot**. Take three shots each to build friendship. Walk
  away or turn away and press **E** to finish early.
  These visits and jobs work without local AI.
* **Companions** at home offers adoption and care. Mapped shelters have
  cats and dogs. Pet shops have guinea pigs and fish. Bring the right
  food. Each walk with a cat or dog uses one feeding.
* Choose **Paint, siding and porch → Bedroom & bath** from the hall
  to fit a furnished layout. Remove freestanding indoor furniture first.
  Remove the layout to furnish the open room again. The first fireplace
  bundle is included. Buy dry firewood for later fires in Career.
* **Add greenhouse & livestock** puts a greenhouse, chickens and a goat
  behind the house. Buy **Seed & feed** in Outdoor supplies. Use **Plant,
  water & feed** at home. After three real minutes, including time away,
  collect tomatoes, eggs and milk for your kitchen.

### Sandbox and construction

Press the backtick key or choose **Pause → Sandbox**. Type a command and
press Enter, tap a preset, or use left/right for tabs, up/down to choose and
A to run. Escape backs out. Console actions run locally. For a separate
profile with free building and vehicle service, use
`POCKET_OPEN_MODE=1 make explore`. Wallet changes in Career persist.

| Try | What happens |
| --- | --- |
| `money 100000` | Add cash, up to $1 million per command. |
| `god`, `repair`, `fuel` | Toggle vehicle protection, repair a road vehicle or fill its tank. |
| `spawn pickup` | On foot outdoors in town, park a vehicle nearby. Resume and use E to enter. Spawn offers eleven vehicle types, up to twelve parked spawns per outing. |
| `time night`, `weather rain`, `season winter` | Change the scene. Use World for more presets. |
| `buy lot`, `inspect`, `build next` | Face a level clearing on the regional map. Buy a game lot 10 m ahead. Stay within 16 m and outside the foundation. Advance six times through grading, utilities, foundation, walls, roof and finish. |
| `paint sage`, `home` | Change the siding or toggle a marker for your nearest lot in this region. |
| `place sofa`, `place lamp`, `remove` | Face an empty side of a finished house to furnish it or decorate outside. Remove the nearest decoration within 5 m. |
| `rebuild` | After a hard crash boards up a mapped facade, stand within 14 m. Run once for scaffolding and again to restore the facade. |
| `where`, `reset` | Check the edit count or clear **all** lots, decorations and damage in the current profile after confirmation. The wallet, garage and original scenery stay intact. |

Each local change takes 20 binary bytes, encoded as 25 characters in the
existing profile for one atomic save with the wallet. Up to 256 edits share
a two-character version header. Damage uses the mapped feature ID where
available and a location on its frontage. The game regenerates geometry
from these records, leaving downloaded map data and caches alone.

For solo basketball, choose **Shoot hoops** at a fitted arcade counter
or use **E** near a cabinet built with `place arcade`. Walk back, face the
rim and use **E** or the on-screen **Shoot** action to throw. The game
adjusts power for distance. Turn to aim left or right. Face away and
use **E** again to finish.

At eligible tall, flat-roofed storefronts, choose **Counter → Lift to sky
lounge**. Wider buildings also have a gallery one floor below. Take
the rear stairs from the left side of the gallery to the right side of the
lounge. Use E upstairs for the return trip to street level. In the seaplane, switch between chase
and instruments with **0** or **Pause → Flight controls → View**. Beside a
moving freight container, use **Jump** to board and again to hop off over
clear ground. In a helicopter, match speed and direction, descend gently
onto the container roof and lift off to leave it.

In chase view, the floatplane and helicopter carry red left and green right
position lights, a white tail light, a pulsing red beacon and white strobes.
In low light or weather, the landing beam comes on automatically within
40 m of the ground. Fixed-wing aircraft need the gear down and a shallow
bank and pitch.

Night views use mapped lamps, lit windows and a sample of lights along
urban highways, shopping streets, parking lots and freight yards. Where
fixtures are missing, the game estimates positions from nearby roads and
venues. Park lights stay near the street. Grid outages affect these lights
while solar lamps stay on. For Puget Sound, run `make regional-scenery`
once to include road lighting tags and port outlines in a pre-v33 pack.
Older packs still work using road widths and nearby development.

The opt-in walk and ski games use one player's device as host. Use a
trusted local network. UDP packets contain game state and a plaintext
join code. The sandbox, console, saves and local edits are single-player.

### Regional households

For mapped homes with a matching postcode, fictional households use the
[2020–24 American Community Survey](https://www.census.gov/programs-surveys/acs)
five-year estimates for ZIP Code Tabulation Areas in Washington and Alabama.
B11001 weights living alone, sharing with a nonrelative, married couples and
other families. The scene can show one additional resident. Independent
draws use B05002 for birthplace context in optional conversations and
B19001 for a small change in the odds of cheaper or costlier meal requests.
These are area statistics. No real household records are used. Missing codes
and samples with fewer than 100 estimated residents or households keep the
default generation rules.

The game reads the small bundled table offline. To regenerate it from
Census Reporter, run `python3 tools/compile_households.py 01 53 > /tmp/households.tsv`
from `pocket/` and compare with `graphics/assets/households.tsv`. Run
`make regional-scenery` once to refresh older maps with the latest
manufactured-home defaults and available postal tags.

### Jobs, scanner and driving

Regular play is family friendly by default. Press Escape or Start, or tap
**Pause**. Use **Jobs** to pick an express delivery ($8 or $13) or a
lighting repair ($23). Follow the name, bearing and distance. Park, get out,
walk through the marked entrance and use **Counter**. A delivery to an outdoor
counter can be completed beside it. For repairs, cycle pairs of lights until
all three are green. Each location pays once per profile. Jobs use nearby
mapped locations, so availability varies.

**Pause → Career** shows your wallet and links to the following services.

* **Garage** finds an auto shop. Park there to pay for damage repairs (up to
  $2,500), paint ($500), a street tune ($3,200) or a return to stock ($350).
  Paint and tuning on personal vehicles carry into future drives of the same
  model. Each of the three bays also saves an individual personal car or
  van, including its paint, tune, damage, fuel level and fuel-use setting.
  Use **Car lot → Find car lot** to buy in person. Visit **vehicle licensing**
  and select an empty bay to register your current car or title your purchase.
  Driver licensing is separate. A newly titled purchase waits at the assigned
  garage. Select its bay for directions, then collect it on foot there.
  **Store and exit** returns your registered car to that garage. To release
  a registration, take that vehicle back to vehicle licensing.
  **Title courier** ($14) and **Dealer transfer** ($22) use mapped
  service locations where coverage permits.
* **Insurance** sells one roadside repair for $400 or three for $900. Enroll
  in a vehicle with less than 15% damage. Stop in an eligible vehicle with at
  least 15% damage and file a claim here. The deductible is $200 per repair.
* **Construction** offers storefront retrofits and cleanup near active wrecks.
  Survey the site on foot, collect supplies from the marked entrance, return
  to install them, resume for eight seconds and sign off. Use this page within
  six metres or visit the counter. Costs come out of the invoice. After one
  project, $4,500 registers your own firm for larger jobs. At the site, you can
  send a crew for the quoted labor cost. Your firm adds 20% to materials
  and labor. Return for sign-off after 20 seconds
  of gameplay (10 after three projects). Work orders track completed sites
  without permanently editing the scenery.
* **Equipment** sells a runner alert sensor ($1,200), low-light boost ($2,800)
  and scout drone ($4,800). Select an owned item to toggle it. Launch the
  drone outdoors on foot, then resume. Move with WASD or the left stick,
  look with arrows or the right stick and change altitude with Q/E or
  D-pad down/up. On touchscreens drag the left half to move and the right
  half to look. Fly up to 65 metres from the pilot. Press R, B or **Recall**
  to return to the pilot.
* **Navigate to assignment** uses the driving route planner for a fixed job
  or construction stop. Update the route after each handoff.

Career is the default. Use `POCKET_OPEN_MODE=1 make explore` for free auto
shop service. The two profiles use separate local files, `rainier-career.json`
and `rainier-open.json`, in the app state directory. The wallet, completed
sites, construction project, firm, coverage, equipment and garage setups
persist. Traffic, active field missions and ordinary deliveries are temporary.
Mayhem is a separate opt-in in either profile.

**Pause → Missions** starts assignments in the 3D world. Use up and down
to move through long lists or tap **Prev** and **Next** to change pages.

* **Personal shopper** uses fitted grocery and convenience stores. Follow the
  order to the marked shelf, look directly at the named product and press
  **E**. Take the customer basket to **Checkout 1**. **Grocery pickup**
  adds a final handoff at the customer's car when one is available.
  A large enough mapped mall can fit a small indoor arcade. **Mall runner**
  collects a shirt and lunch from the kiosks for the pickup desk.
* Look near a furnished single-family house for **HVAC service**, **Cable
  installer**, **Porch construction**, **Home maintenance** or **Pressure
  washing**. Press **E** and stay by each marker until the work finishes.
  Serviced condensers and cable boxes remain at that address. An outage
  can interrupt the last test. Check again after service returns. Finished
  cedar rails and painted door trim also stay with the house.
* **Garden carpenter** builds a cedar trellis on a fitted planter. Return
  to Missions at the same house for **Nursery gardener**. Face each
  marker, press **E** or Action and stay close until the step completes.
  Tomatoes ripen in three real minutes, including time away. Reopen the
  local paper for updated growing times or the **Produce picker** ad.
  Deliver the crate to the porch and keep one tomato for cooking if
  there's space. The trellis stays up for another crop.
* **Solar installer** fits two lights at homes with clear spots beside
  the path. Collect the kit, set both lights and test the sensors.
  Completed lights switch on at dusk and stay lit during grid outages.
  Your career saves fittings by address without changing the map files.
* **Garbage truck** and **Street sweeping** supply their own trucks. Walk
  up and press **E** or **Action** to relieve a local driver. You get the
  remaining stops and their pay. In Mayhem mode taking a moving truck
  also triggers a theft alert. To reserve a shift on foot, use **Pause →
  Missions** or the newspaper's **Help wanted** pages. Follow the marker
  and enter the assigned vehicle. No license, application or owned truck
  is required. Look on residential two-way streets with at least two
  addresses on the same side and room to stage the truck. A background
  planner looks for a second run of addresses in another neighborhood.
  Check the stop count before taking over. If you claim the short route
  first, the dispatcher keeps it unchanged. Follow the moving marker
  between streets. The brushes and lift stay off during transit.
  Both trucks have cab-over views with taller mirrors, diesel gauges
  and a work indicator. Each pickup adds weight and increases stopping
  distance.
  * For refuse, face forward in the right lane and stop beside the wheeled bin
    for three seconds. The side loader lifts, tips and returns the bin.
    Moving away interrupts the pickup.
  * Sweep the trail of leaves in order at 1–12 mph. The brushes engage
    automatically. If you miss a patch the marker stays there.
  * **E** lets you get out and resume in the same truck. Finish the last
    stop to get paid or use **Missions → Abandon mission** to quit.
* **Brake inspection**, **Tire rotation** and **Oil service** are available
  at open, powered repair shops with a fitted service bay. Press **E**
  at the marked stations and stay close until each action finishes.
  Use the lift and wheel dolly to swap pairs and torque the wheels.
  For oil service, drain the oil, replace the filter, lower the car,
  refill and check the level, then recycle the used oil to get paid.
  The amount shown is your pay for completing the service ticket.
* Find an open branch in **Missions** or ask about work inside. Look at
  equipment within reach and press **E** or **Action**. The prompt shows
  which item you are facing. Return during opening hours if it closes.
  Banks and larger post offices have a public queue. Go around the
  right end of the counter under **Staff** to access the equipment.
  Branch depth depends on the building footprint and mapped interior walls.
  * **Bank teller** — count the requested amount with the drawer's $5,
    $10 and $20 bills. Check the customer's preference. Use **Undo** to
    return the last bill and **Pay** to submit the withdrawal.
  * **Library assistant** — take a return from the cart and match the
    book's Dewey number to the range on a shelf. Reshelve three books.
    At a large branch, face a catalog terminal and press **E** to find
    the range for the book in hand or browse titles without a book.
  * **Book delivery** — pick up a library hold at the returns cart, then
    bring it inside the named resident’s front door on the indicated floor.
  * **Postal clerk** — weigh each parcel at the scale. Parcels over 20 lb
    go to Heavy. Use Local or Outbound for the others as marked.
  * **PO box clerk** — in a full mailroom, collect letters at the scale.
    Match each address to the numbered slot on the staff side of the boxes.
  * **Postal carrier** — available at a full mailroom with at least two
    nearby mailboxes. Collect the letters at the scale during opening
    hours, then visit up to four delivery addresses in order. You can
    finish after closing. **Mail route** still starts in the neighborhood
    without a branch pickup.
  * **Collect outgoing mail** and **Letter sorter** appear at a full post
    office when there is corresponding local mail. Pick up an outgoing
    letter at the sender’s box and take it to the staff scale. For sorting,
    read the address at the scale and file the envelope in **Local**.
  * **Mail truck** — during daytime, look for a white truck with an envelope
    on its side. Pick its round in **Missions** or approach the cab and
    press **E** to take over. Stop beside each mailbox and wait for the
    carrier to return. Relief pay covers the remaining stops.
    Use **Check mail** at a box to see the incoming letter’s status.

    Local letters have a separate queue for each ground-floor household.
    A carrier collects outgoing letters on foot and a clerk sorts them in
    fitted branches. Collection and sorting can also advance out of sight.
    Trucks cover eligible streets and carriers walk short rounds elsewhere.
  * **Parcel truck** — visit a mapped post office or postal depot between
    7 am and 8 pm. Allow space for a van at the curb. When the planner
    finds a round trip, the carrier loads at the branch, picks up an outgoing
    package, returns to sort and reload, then delivers to up to two buildings
    before driving back. Take over at the cab or through **Missions**.
    Follow the moving marker, stop facing forward and wait for each handoff.
    The marker includes the destination floor and postal code when available.
    At apartment mailboxes, check the parcel rows for the recipient and status.

    Rebuild older scenery once with `make regional-scenery` to include mapped
    postal codes. The planner favors addresses in the same ZIP and checks for
    connected streets and a curb on the door side. Older maps still work by
    proximity. Real streets, post offices and addresses come from the map.
    The game generates the manifest and sequence, with one household per
    modeled floor. It does not have official carrier territories or schedules.

    One parcel van operates at a time. Beyond 400 m, elapsed game time advances
    its driving and stops. Residents collect parcels when home. The neighborhood
    save keeps the last 256 parcel destinations and receipt states. Active
    vehicle trips restart on a new session. PO box jobs have separate manifests.

* **Cinema usher**, **License clerk**, **Gallery registrar** and **Museum
  technician** still use timed counter stations. Press **E** at the marker
  and stay nearby until each step finishes.
* **Hospital porter** starts near a mapped hospital with a fitted ward.
  Walk through the entrance and press **E** at triage to collect supplies.
  Restock bays 01 and 02, then check back in at the desk for payment.
  Supplies last three simulation minutes. Staff walk rounds between the
  desk and both beds. Check the local paper for admissions and restocks.
* **Patient belongings** appears when a patient arrives by emergency
  transport. Pick up the bag at triage and follow the bay number. It can
  change if another patient goes home. Discharge ends an unfinished job.
* On **Restore power** rounds a crew can approach on foot along a clear
  frontage if the truck cannot reach a curb. After the neighborhood check,
  the marker retraces your walk back to the crew. Outdoor markers can
  detour around walls recorded in the collision mesh. The distance shown is
  straight-line distance to the final stop.
* **Moving day** pays $29. Start on foot near a mapped home with a
  bedroom, kitchen and basement bathroom. Pause on the front porch for
  1.5 seconds to pick up each carton. Carry it into the indicated room
  and pause there to unpack. Follow the next prompt back to the porch.
* **Home inspection** pays $72. Follow the prompts through both floors
  of the same home. Face each fixture for 1.5 seconds to check it.
* Pedestrians close to eligible homes also offer these jobs. With speech
  synthesis, choose **Odd jobs?** to hear the request. Select the priced
  action to accept. The resident remembers the last job you completed
  for them. A passerby can share a job even without local AI.

For the courier
escort or police convoy, drive behind one or two moving traffic vehicles on
your level. Follow the blue markers for 250 or 500 metres. Keep between
5 and 110 metres away and avoid damage. Losing formation for 12 seconds,
losing a tracked vehicle or changing cars ends the job. The convoy uses
existing traffic, which still chooses its own route.

On foot, escort the lost operator within six metres, face each relay within
14 metres for two seconds, or defend a post by getting within three metres
of incoming runners. A partner covers one side of the post. Change their side
from **Missions**. These jobs need a mapped walking path. In **Relay
recovery** you can also center the drone crosshair on each marker from
within 24 metres and keep a clear view for two seconds.

**Pause → Pocket** runs a small Pocket window host with the clock, calendar
and shortcuts to the game menus. Open Pocket again inside it and choose
**Rainier walk** to return to the same game. Use arrows and Enter, a D-pad
and A, or tap. Back or Escape steps out.

**Scanner** monitors simulated incidents and tow assignments on channel 01.
When no crash takes priority, it reports a nearby outage, its bearing and
distance, the crew number and whether a repair is available in **Missions**.
Near a walking path, choose 02 to find a hiker or 03 to record Bigfoot knocks.
Follow the signal on foot. For a recording, face the sound for three seconds.
Return near your starting point with a clear signal to collect the reward.
The scanner uses no real radio or live feed.

In a car, **Driving controls → Fuel use** enables consumption for that vehicle.
Stop within nine metres of a mapped pump and use **Refuel**. Fuel costs $4 per
US gallon and the pump sells a partial fill if funds are short. Turn fuel use
off to continue a trip with an empty tank.

### Optional Mayhem mode

Launch with the environment flag for this session. For example, run

```sh
POCKET_MAYHEM_MODE=1 make explore
```

* **Missions** adds a crew convoy with a patrol alert halfway through, plus
  Blackout. Follow the three night markers on foot. Completing the challenge
  opens the same local outage as a storm where service is mapped.
* Look in **Jobs** or **Missions** near a bank with a walk-in lobby. Its vault challenge pays
  $12,000 once per location. Use the counter to play the six-move light puzzle.
* Take a car and open **Jobs** near mapped parking to find a chop shop buyer.
  Damage reduces the offer. A different paint color adds $750. Stop at the
  buyer, exit, stay beside the car and choose **Jobs → Hand over vehicle**.
* Patrols respond where mapped units and routes are available. A buyer waits
  during a pursuit. When the search countdown appears, staying hidden for
  12 simulation seconds clears it. A repaint at **Auto shop** can end a search
  early if the patrol did not see the car arrive.
* **Driving controls → Driving style** lets the autopilot attempt earlier
  passes and roll through some clear red lights. Normal remains the default.

### Talking to people on foot

Face a nearby sidewalk pedestrian. When **Talk** appears, tap it, press
**E** or **F**, or use the top face button (Y on Xbox). You will hear
both the greeting and the answer. Pick a topic with D-pad up/down and A,
the arrow keys and Enter, or tap it. **Bye** ends with a spoken farewell.
B, Escape, **Leave**, or walking away ends the exchange immediately.
Traffic keeps moving.

* **Bigfoot** opens a local tall tale. Ask **And then?** for the punchline.
  Hikers, skeptics, radio fans and food lovers have different stories.
* **Radio check** plays a three-word sequence. Wait for **Copy** and
  repeat the words in order with the topic buttons. **Replay** starts the
  same code over. A miss lets you try a fresh code.
* **Fox hunt** appears beside a mapped walking path with a suitable target.
  Turn to peak the signal, walk toward it, get within 4 m, then return to
  the starting point. The reading drops behind buildings and hills. Talk
  to someone for a **Hint** or to **End hunt**. Choose **Report back**
  after returning. Both radio games are fictional and entirely offline.
  A hunt lasts for this outing. The host remembers a successful return.

The short exchanges use offline synthetic voices and depend on the weather
and the pedestrian's current activity. Turn off **Street voices** on the
pause screen to keep footsteps and street sounds without speech. The setting
lasts for this session. **Mute** silences all game audio.

#### Optional on-device neural speech

Run `make street-voices` once from the repository root or `pocket/` before
starting the game. Use the same command in Termux, on macOS or on Linux.
The install needs internet access, Python 3.11+ and a C compiler. The Android
download is about 160 MiB including the runtime. Allow about 350 MiB free
during installation. Close and restart an existing game to use the voices.
No graphics quality setting or online service is required to play.

The installer checks the SHA-256 of each download, builds a small native
helper and uses it to generate the player prompts locally. Pedestrians
use 16 voices with stable pacing per character. A background process speaks
the game's short contextual lines using Kokoro on the CPU. A new line may
take a moment when the model is cold. Walking away cancels the exchange.
The game keeps up to 32 recent lines in memory and unloads the model after
a minute without synthesis. The existing Flite voices cover missing installs
and synthesis failures.

The files live under `$XDG_DATA_HOME/pocket/rainier-walk/kokoro-v1-sherpa-1.12.20`
(default `~/.local/share/pocket/rainier-walk/kokoro-v1-sherpa-1.12.20`).
For bundled voices only, launch with `POCKET_TTS=bundled make explore`.
The optional installer obtains the [Kokoro v1.0 model](https://huggingface.co/hexgrad/Kokoro-82M)
in [sherpa-onnx's int8 conversion](https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models)
and the [sherpa-onnx 1.12.20 runtime](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v1.12.20).
Keep these local dependencies and generated audio outside source and release archives.

#### Neighborhood memory

Talk to a pedestrian, finish the greeting and visit them again. **Weather**
can recall a change since your last meeting. **Plans** can bring up a
commute, a wreck or a tow truck. Bundled recordings cover the games,
stories and core topics. A speech helper adds more personal greetings,
opinions, plans and local memories. **Your name?**, **Workday?** and
**Project?** use the same pedestrian identity on return visits. Names,
occupations, interests and speaking styles can recur across the population.

For generated replies, install llama.cpp (for example, `brew install llama.cpp`
on macOS) and run `make street-dialogue` once. This also sets up the voice
pack and downloads the pinned [Qwen2.5 0.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF)
model (about 490 MB) outside the repository. Restart the game and look for
**Street voices → Local AI** in Pause. The game runs inference locally on a
worker for Weather, Plans, Bigfoot, Workday, Project, follow-ups and nearby pedestrian replies.
**Tell me more** uses the last generated line in this conversation. The
model has no control over missions, incident reports or money. Missing or
slow helpers and unusable responses fall back to scripted speech.
Nearby pairs pause for two game minutes after an exchange.

Set `POCKET_LLAMA` to a compatible llama.cpp completion executable or
`POCKET_DIALOGUE_MODEL` to an alternative ChatML GGUF file. Set
`POCKET_DIALOGUE_MODEL=off` to keep speech without local generation.

Nearby pedestrians on foot can see incidents in front of them on their
level within 18 m. When a witness finishes speaking, listeners within 7 m
can remember it as hearsay. Walls block both checks. Reports stay within
120 m, expire after three minutes of game time and clear on world changes.
Only pedestrians simulated near the player take part.

Open **Counter** in a participating shop to choose a delivery. Offers show
the destination, distance and pay ($5, $8 or $11 for longer runs). Follow
the bearing and gold marker, then enter the destination and choose
**Counter → Hand over order**. You can cancel at another counter. Cash and
the active job last for the current game.

A successful delivery counts at its destination. New jobs favor less
frequently served shops within 50 m of the shortest available trip. A
customer in the room at handoff can recognize you later. On leaving the
world, the game saves up to 256 acquaintances, 256 hunt hosts and 256 shop records
in `rainier-people.json` under the shell state directory. It stores hashed
game identities, counts, previous weather and activity, without transcripts.
To start fresh, close Pocket and remove that file.

#### Try another voice engine

Set `POCKET_TTS` to the absolute path of a **trusted** local folder with
an executable named `speak` and a `voices.json` file. The helper runs as
your user. Example manifest for an engine with five numbered voices follows.

```json
{"version":"example-v1","cast":[[0,1],[2,3]],"player":4}
```

Each nonempty cast list supplies voices for one pedestrian model. A
single-voice engine can use zero in both lists and for the player.
Increment the version when replacing model weights or changing speaker IDs.

The helper starts in its folder and stays alive between lines. Read one
UTF-8 line from stdin, for example `2 1.03 Good to see you.` with a final
newline. The first two fields are the voice number and speed multiplier.
Write a native-endian unsigned 32-bit byte count to stdout followed by
that many bytes of mono signed 16-bit native-endian PCM at 22,050 Hz,
at most five seconds. Flush each response. Log to stderr. See
`native/street_tts.c` for the default implementation.

```sh
export POCKET_TTS=/absolute/path/to/voice-pack
make npc-benchmark
make npc-voice-preview
make voice-cache
make explore
```

The first two commands time three identical phrases per distinct voice
in isolation, including the player. The preview also writes dry WAVs and
a JSON index to a fresh folder under the cache. Timings measure complete
line generation and separate SQLite reads. They exclude playback and
game frame time. Neither command downloads a model or fills the game cache.

The game reuses complete lines keyed by engine, voice, pace and text.
The worker keeps up to 64 MiB of audio plus SQLite overhead in
`${XDG_CACHE_HOME:-~/.cache}/pocket/rainier-walk/speech-v1.sqlite3`.
Optional `make voice-cache` fills player prompts and first greetings at all
character speaking rates ahead of time. This can take several minutes
and can be interrupted and resumed. Delete the cache with the game closed
to reclaim space. This leaves acquaintance and shop history intact.

### Scene lighting

In Rainier Walk, press **Esc** or open **Pause**. Set **Time of day** to
**Night**, **Scene lighting** to **High** and **Season** to **Winter** for
holiday lights where available. Use **Weather** for snow, rain or fog.
These controls also appear when exploring on foot.
**Auto** lowers the render size in steps when frames stay slow and restores it
after sustained headroom. While driving, one quick frame offsets one slow
frame so occasional spikes leave quality alone. Sustained overload can drop to
56% on each axis while keeping the instruments and menus sharp. **Low** draws
at 70% on each axis in views at least 480 × 300, keeping headlight pools
and wet asphalt but skipping the extra effects. **High** uses full resolution, edge smoothing, light bloom, wet-road
reflections and visible beams in mist, rain and snow. In regional views, High
also blends two frames using camera motion and depth, and traces reflections
of nearby lights on wet surfaces. These passes need two extra textures
(about 3 MiB at 800 × 480). Turn down lighting if the device struggles.
Text, controls and in-game camera photos keep their original resolution. Try **Dense fog** or
**Downpour** at night, or **Winter** in a town with festive lights.

In a car, use **0** or **View** to switch between the cabin and chase camera.
Press **R**, use the controller's **left bumper**, or tap the centre mirror
to look back. Repeat the control or tap **Front** to face forward. Vehicles
with obstructed rear glass use a reversing camera. Low uses separate crops of a
single wide rear view, refreshed at most once every 110 ms. High on supported
devices rotates through the three mirror positions, updating one per refresh.
Looking sideways prioritizes that door mirror and the centre mirror. The full rear view
updates every frame. Move the right stick partway to glance through a side
window. Pull diagonally back for a shoulder check or straight down to look
behind. Release to return to the selected view. Looking around leaves
steering and navigation unchanged.

The instruments and engine note share one automatic gearbox. The classic
car has a round speedometer, pickups have twin gauges, electric cars show
motor speed and brake demand, and sports cars have shift lights.
Wet pavement, snow and loose verges reduce traction. Passing traffic changes
pitch with relative motion, and tunnels add a short echo.

For live frame timings, use `POCKET_FRAME_STATS=1 make mobile` on Termux
or `POCKET_FRAME_STATS=1 make explore` on desktop. Every 60 presented frames
the terminal shows FPS, median, 95th percentile and maximum frame intervals,
plus the median time inside composition and presentation. For the longest
frame, the report splits the time before composition (including simulation
and idle waits) from composition and presentation (including driver waits).
Compare continuous movement at the same window size and setting after the
scene loads. For unattended runs add `--verify-frames` to
`tests/integration/road_trip.py` to include frame intervals and collection pauses.

While driving with Pillow installed, the scenery worker prepares texture
levels and the renderer transfers up to 2 MiB of local aerial imagery per
frame. The previous tile stays visible until the replacement is ready.
Compatible GL drivers reuse two meshes for distant hardwood and conifer
crowns. Older drivers expand the same shapes into ordinary triangles.

To drive the Seattle SR 99 tunnel with the installed Puget Sound scenery, run
`make gui EXTRA="--outing sr99-southbound"`. Use `sr99-northbound` to start on
the S Royal Brougham Way approach. Add `--autopilot` to either command to
start driving toward the tunnel exit. Steer, brake, accelerate or press **Stop**
to take over. You can also add `--autopilot` to the SR 99 profiling command below.

To drive the recovery truck, run `make gui EXTRA="--outing sr99-northbound --tow-test"`.
You start in the wrecker. Autopilot reverses to hook a disabled sedan, then heads
for the tunnel exit. You can take the wheel during pickup or towing. Starting an outing with autopilot selects **Vehicle max** on clear pavement. On a mapped multilane freeway, autopilot checks for a gap to the left to pass slower traffic and returns right when clear.
Press **]** or use **Pause → Driving controls → Autopilot speed** to switch between
**Vehicle max** and **Route speed**. Route speed targets 55 mph on SR 99 and up to
10 mph over the posted speed on other mapped freeways. Both modes slow for bends, traffic and stops.

On foot, face a barrier or the side of a
stopped car and press Space or tap **Jump** to vault it. The same control climbs
a marked fire-escape ladder from its base or descends from its roof landing.

In a car, tap **Navigate** or press **M → Find destination**. Type a place,
city, or street address, press **Enter**, then select a result. Nearby places,
bundled landmarks, and locality names are available immediately. For mapped
house numbers and region-wide places, run `make places-index` once from the
repository root with osmium-tool installed. It reuses the Sound scenery
extract or acquires it during preparation. To index an existing OSM region,
run `make places-index EXTRA="--source /absolute/path/region.osm.pbf"`.
Search runs offline. The index is stored in the local Rainier Walk data
directory, or at `POCKET_PLACES_INDEX` if set. Map coverage determines which
addresses are available. The Places menu also offers the nearest repair shop. Press **P** to engage or disengage autopilot. The same action is available in **Pause → Driving controls**. Join the marked route facing the destination. Steering, accelerating, braking or pressing **Stop** returns control to you. The car follows the selected route to its last mapped road point.

A low-speed nudge lets a pedestrian step aside. An injury calls medical responders
and alerts a patrol when you are driving. Stay near the scene to see the response
status, assessment and transport. For a fatal impact, the medical crew calls a
coroner after assessing the pedestrian.

For longer drives, `make road-trip` downloads and indexes the OpenStreetMap
extract for a US state named in `FROM`, `TO` or `VIA`. Use a comma followed
by the state name or its two-letter abbreviation. Unqualified trips use the
installed default graph, or Washington on a fresh install. Preparation
needs osmium-tool, disk space for the extract and graph, and a Python supported
by the pinned pyvalhalla wheel (Python 3.12 on Apple Silicon with macOS 15 or
newer works with the published wheel). The generated graph and address index
live in the local Rainier Walk data directory.

```sh
make road-trip FROM="Birmingham, AL" TO="Huntsville, AL" VEHICLE=sports-car RATE=12
make road-trip FROM="400 Broad Street, Seattle" VIA="Snoqualmie Pass" TO="Easton" RATE=12 SEASON=Winter WEATHER="Snow flurries" DEPART=2026-12-15T09:00
```

Add `VERIFY=1` to run an unattended drive with a temporary save. It prints a JSON
result with the final position, damage and longest stop. The command exits
successfully on arrival. It fails on disengagement, disablement, a stop within
four metres for 180 simulated seconds, or travel on the wrong level of a
mapped bridge or tunnel. A level failure includes the deck IDs and vertical error.

For a repeatable night drive, add `WEATHER=Downpour` and
`EXTRA="--verify-night --verify-lighting High"` to the same `VERIFY=1`
command. Repeat with `Low` and `Auto` for the same road and weather.
Include `--verify-frames` in `EXTRA` to add frame timings to the arrival
report. Measurement starts at the first presentation during the trip and
includes scenery streaming. The report gives the median, p95, p99 and maximum
in milliseconds, the number of intervals over 50 ms, and the longest observed
garbage collection in each generation. For the slowest interval, compare
`longest_frame_poll_ms` (scene updates) with `longest_frame_present_ms`
(drawing and presentation). The remainder appears in
`longest_frame_outside_scene_ms` and includes other shell work and waiting.
GC can overlap either measurement. Use `POCKET_FRAME_STATS=1` for the live
frame log. The verification options apply only to the temporary session.

A scenery handoff can be a new street cell, a photograph or a new elevation
grid. `frames.height_handoffs` counts changes to the height sampler.
`frames.worst_ground_change` compares the previous and new ground at the same
world positions under the car and 10, 25 and 40 m straight ahead. The
reported change is in metres. `frames.ground_bands` also measures 12 m
to either side at those distances and at 60, 80, 120, 160, 300 and 450 m ahead.
Each band reports its worst change and the active survey center and width
on each side of the handoff. On a bridge this samples the ground below
the deck. A zero `outside_detail_frames` count only confirms that the car
stayed within the loaded street mesh.

Desktop outings that start with high scene detail target 60 Hz. Mobile and
low-detail starts retain the 45 Hz target. These are pacing targets. The
simulation rate and the number of frames rendered per second are independent.
Check `frames.source_revision` for the Git revision of the verifier checkout
(`-dirty` indicates tracked edits, `null` means unavailable). Compare
`frames.target_fps` from the running outing with `frames.average_fps` measured
over completed presentation intervals.

Use `frames.longest_frame.phases_ms` to locate a hitch in one interval.
`wait` totals time inside the event selector, including wake-up delays.
`frames.longest_frame.selector` reports the number of calls, the longest
single wait in milliseconds and the timeout requested for that call.
A long interval can contain many short waits between presentations.
`shell` is the remaining time outside the scene update and presentation.
During presentation, `scene_work` covers scene preparation, uploads and
overlays outside the native draw, `native` measures the draw itself,
`swap` measures the display present call, and `composition` covers the rest.
These times plus `poll_ms` account for the interval, subject to rounding.
`frames.phase_ms` summarizes each phase across the run. For repeated hitches,
`frames.over_50_mean_ms` gives the average cost of each phase, including
`poll`, over just the intervals longer than 50 ms. It is `null` if none occur.

The first native draw and its stage times are separate from ongoing
`native_stage_ms` percentiles. Stage times measure CPU submission and
driver waits. Queued GPU work may complete during a later stage.
For a repeatable pacing check, use the same machine, window size, quality,
route, traffic rate and weather. Add `--verify-p95-ms 33.4 --verify-max-ms 50`
to `EXTRA` for an example 30 Hz target with a 50 ms stall ceiling. Either
option enables frame reporting. Exceeding a limit or measuring no intervals
returns a nonzero exit status and adds `frames.budget_failures` to the report.
The navigation result still records whether the car arrived.

For a short GPU check from the repository root, run

```sh
POCKET_RIVER_QUALITY=high make road-trip FROM=Seattle TO=Bremerton ROUTE=2 VEHICLE=sports-car RATE=1 VERIFY=1 EXTRA="--verify-lighting High --verify-frame-limit 600"
```

The limit enables frame reporting and ends the run with `sampled` after
600 presentation intervals. A sample says nothing about arrival. Omit the
limit and include `--verify-frames` for a full drive. Keep the window size
fixed and try the same drive with `WEATHER=Downpour` and `--verify-night`.

Check `frames.gpu.renderer` and `render_sizes` before comparing results.
The latter counts draws by actual 3D viewport size, including resolution
changes. The `software` flag recognizes common software renderer names.
On drivers with ARB or EXT timer queries, `elapsed_ms` measures the native
scene on the GL timeline, including mirror refresh and post-processing.
It excludes the shell, swap and uploads submitted separately. The first
draw arms the probe. Results arrive asynchronously, so a slow GPU sample
cannot be assigned to the frame that read it. Pending results at shutdown
are omitted. A full query queue increments `skipped` instead of waiting.
Unsupported drivers report `timer_supported=false` and `elapsed_ms=null`.
On High, `direct_frames` counts measured draws that rendered straight
into the color and depth textures used by post-processing. The original
copy path remains available if the driver cannot render into those
textures. The grid counters cover camera-clipped survey strips in main
and mirror views, including strips split around higher-resolution terrain.
Each disjoint strip counts as one row. Small uncut grids use a single
draw and are excluded.

Add `--verify-gpu-passes` for a longer diagnostic replay. It rotates one
asynchronous query per draw between the whole scene and six main-view
passes. `frames.gpu.pass_ms` reports sample counts and percentiles for
terrain, neighborhood geometry, roadbed and imagery, sky and glass, city
light sprites and post effects. Wet screen-space reflections run in the
same shader as bloom and anti-aliasing. Compare matching dry and rainy
runs to investigate that pass. Inactive passes produce no samples.
Samples come from different frames, so their percentiles do not add up.
Leave this option off for a full-rate GPU budget check.

On the single-sample High render target, the regional terrain pass tests
distant detail against the pixel centers for the current camera and temporal
jitter. Even a subpixel light stays in the draw if its bounds can reach a
sample. This can increase the number of ranges in a multi-draw while
reducing vertex work. In forward views the final filter skips pixels
behind the car roof and hood or the opaque rows of a jet or floatplane
instrument panel. This leaves the source texture and its filtering margins
intact for reflections and temporal history.

An optional `--verify-gpu-p95-ms 25` checks an example 25 ms scene budget.
It fails on detected software rendering, missing timing data, skipped
queries or a p95 above the limit. Check frame intervals separately for
gameplay pacing. A fast GPU can still wait on simulation or streaming.

Reports include the last eight damaging impacts from traffic and scenery,
with coordinates, speed in metres per second, route leg, deck and added damage.
Manual driving input ends an unattended run with `manual takeover` and a
nonzero exit status. Omit `VERIFY` and the verification flags to take over
and keep playing. Routes with a ferry carry the car across the water on the
planned sailing schedule, then resume driving on the arrival side.

For a quick offline check of underpass joins, lane tapers and retaining walls,
run this from the repository root with Python 3.11 or newer.

```sh
python3 -m unittest discover -s pocket/tests -p test_shared_decks.py
```

For a rendered check, use the following command from the same directory.
Look at the printed route list. If the first route uses the ferry, select
the listed I-5 alternative with `ROUTE=2` when it is second.

```sh
POCKET_RIVER_QUALITY=high make road-trip FROM=Seattle TO=Bremerton VEHICLE=sports-car RATE=13 VERIFY=1 EXTRA="--verify-lighting High --verify-frames"
```

The first trip needs network access for missing tools and extracts. Subsequent
trips reuse the local graph. For international or multi-state routes, pass
`OSM_PBF=/absolute/path/region.osm.pbf` covering the entire drive. To make a
custom extract the default for unqualified trips, use `make road-trip-index
OSM_PBF=/absolute/path/region.osm.pbf`. Available routes are printed with
distance and estimated time. Use `ROUTE=2` to select a listed alternative or
`VIA` to require a stop. In a car, Places offers the available route choices
after a search. The tunnel planner retains the current road deck.

The van starts on autopilot. Use `VEHICLE=sports-car` for a sports car.
Select **Pause → Driving controls → Autopilot speed → Vehicle max** to let it
look for passes earlier and exceed the route estimate where curves and traffic permit.
Use **Pause → Driving controls → Simulation speed**
to run the drive, nearby traffic and signals together at ½×, 1×, 2×, 4×, 12× or 30×.
The driving HUD shows simulated seconds per real second alongside the requested rate.
For a custom multiplier, pass a positive finite number such as `RATE=7.5` or
`RATE=45` to `make road-trip`.
The speedometer shows road speed. A slower leader, a red light or a tight turn
can lengthen the trip. Heavy frames can also reduce the achieved simulation rate.
Steering or braking returns control and the clock to normal speed. **P** re-engages
autopilot when aligned with the route. After a detour, **Navigate → Recalculate
current route** gets new directions from your position to your selected destination.

When a command-line trip leaves the default Sound scenery area, `make road-trip`
bakes a local scenery pack along the itinerary using the routing graph’s OSM
source. Buildings and detailed scenery follow your chosen route. Roads, bridge
decks and traffic cover a wider area around the itinerary and the alternatives
listed at departure, so you can take a nearby exit or detour.
Repeated drives through the same corridor reuse the pack. Keep the source PBF
available for new trips. Elevation and photographic imagery depend on the
installed terrain coverage.

On foot outdoors, open **Pause → Winter gear** to equip **Snowshoes**, **Skis**
or a **Sled** where you are standing. Select **Walk in boots** to pack the
gear away. Snowshoes use walking controls and shorten your stride uphill.
Face downhill and press **Space**, tap **Glide**, or press the controller's
primary button to release the ski or sled brake. Use the same control to
stop. Forward movement pushes off on level snow. Winter or Snow flurries
reduces sliding friction. The Rainier slalom courses remain available in
Mountain sports.

To profile the complete northbound SR 99 drive, including traffic updates,
scenery preparation, full Python collections, native draws and presentation,
run the following. Recording ends when the car stops at the far exit. Closing the window early saves a partial trace. The summary reports intervals between driving frames for the whole outing and for uninterrupted driving with the game focused and its menus closed. The Perfetto trace records changes in focus and menus alongside vehicle speed, position and time spent checking traffic ahead. Omit `--autopilot` for a one-minute manual sample.

```sh
make terrain-profile EXTRA="--mode survey --route sr99-northbound --autopilot --trace /tmp/sr99-drive.json"
```

The graphical frontend builds regular terrain, survey grids and regional
road surfaces in C. The scenery worker uses the same elevation snapshot as
the Python path and submits packed vertices in the original draw order.
Custom surfaces, roads crossing survey boundaries and oversized batches use
the Python path. To compare the two on the same route and settings, prefix
the launch command with `POCKET_NATIVE_GEOMETRY=0`. This setting requires
no rebuild and leaves the OpenGL renderer enabled.

On CPython with matching development headers, the frontend also builds a
native traffic grid, crossing and vehicle contact queries, and wall probes
for finished scenery bins. Movement checks filter cars and wrecks once per
sweep before testing individual steps. Mutable walls and individually
terrain-adjusted edges still use Python. Set `POCKET_NATIVE_TRAFFIC=0` to
compare with the Python implementation, which also runs when the extension
is unavailable. The native scenery worker indexes streamed collision faces
without holding the Python interpreter lock. Python expands individual
cells only when needed.

During active regional play the frontend spaces out full garbage collections
on runtimes with three positive thresholds. Younger collections keep their
usual cadence. Leaving play, opening a menu or losing focus restores the
previous settings and runs an overdue full collection. Long uninterrupted
sessions still have a finite full-collection threshold.

For a repeatable surface comparison across builds, run the following on the same machine with the same scenery pack and window size. The replay moves one metre per frame along the Market delivery route, skips the first 25 frame intervals and measures the next 120. Run several passes to see how much the streaming timings vary.

```sh
make terrain-profile EXTRA="--mode survey --route market-replay"
```

From the repository root, bake the Seattle–Tacoma ground mesh once and launch
the northbound SR 99 drive with:

```sh
make terrain-bake
make terrain-play
```

Seattle is the default. The bake uses the installed Sound survey and Puget
Sound scenery and requires a Python interpreter with GDAL, NumPy and SciPy.
Set `PYTHON=/path/to/python` on the bake command to select that interpreter.
The generated `lowland-mesh.zlib` and two overview grids go in
`${XDG_DATA_HOME:-~/.local/share}/pocket/rainier-walk/`. You can copy them
to the same data directory on another machine. Rebake when the inputs or
grading code change. To launch a different Seattle outing, set `OUTING` on
the play command.

For a terrain walk elsewhere, choose a region name and supply its bounds in
west, south, east, north order. For example, this prepares downtown Birmingham,
Alabama, using NumPy and Pillow:

```sh
make terrain-bake REGION=birmingham MAP_BBOX="-86.812 33.511 -86.797 33.524"
make terrain-play REGION=birmingham
```

Both commands use `${XDG_DATA_HOME:-~/.local/share}/pocket/regions/birmingham/`.
Set `REGION_DIR` to an absolute path on both commands to use another directory.
An existing pack can be played offline. For global elevation with optional
tree cover, use GDAL and the following from the pocket directory.

```sh
make terrain-bake REGION=elbert MAP_BBOX="-106.51 39.07 -106.36 39.17" EXTRA="--source skadi --cover"
make terrain-play REGION=elbert
```

Sources include [Mapzen elevation tiles](https://github.com/tilezen/joerd/blob/master/docs/attribution.md)
and [ESA WorldCover 2021 v200](https://esa-worldcover.org/) (CC BY 4.0).
Tree placement is seeded within tree-cover cells. Species, streets, buildings,
traffic and missions need separate local data. For a trail, put `trail.tsv`
next to `elevation.json` before launch. Use WGS84 decimal latitude and
longitude separated by a tab, one pair per line without headers. Keep all
2–16,384 points inside the pack and consecutive points within 1,500 m.
You start at the first point. Within five metres of a point, pause and
choose **Hike trail** or **Ride trail**.

To bake the default 256 m square at the northbound SR 99 Chinatown entrance using installed Puget
Sound scenery, fine elevation coverage and GDAL, run this from the repo root.

```sh
make terrain-bake-roads
make gui EXTRA="--outing sr99-northbound"
```

The baker fits ground-level streets and shoulders to the survey and saves both
the elevations and draw mesh. Where a steep bank meets the pavement, the bake
adds vertices along the mapped shoulder so the slope ends at the road edge.
Rerun the bake to update a previously prepared square. Driving, walking and flying use that surface from
the first frame in the prepared square. Bridge and tunnel decks keep their
separate elevations. Use `EXTRA="--center LAT LON --width METRES"` to choose
another latitude and longitude inside the
Seattle–Tacoma lowland mesh and an even width from 32 to 1024 metres to prepare
another site. Each bake replaces the active square. To keep several files, set
`POCKET_ROAD_SURFACE` to the desired file path for both baking and launching.
To bake several sites together, repeat `--center LAT LON` and pass
`--output-dir DIRECTORY`. The batch shares the lowland mesh and writes one
`.rbs` file per site. Select a file with `POCKET_ROAD_SURFACE` before launching.
The first launch for that file may need to prepare its regional mesh.
Rebake after updating regional scenery or fine survey inputs.

In a tow truck, back slowly up to either end of a stopped vehicle to hook it.
For a longer pull, get out and press **T** at the rear lift, walk the hook to
the vehicle and press **T** to attach. Return to the truck and use **T** to
reel or pause. **Y** releases the cable. The same actions have touch controls.

On Debian:

```sh
sudo apt-get install build-essential python3-dev libsdl2-dev libgl1-mesa-dev python3-pil
make explore
```

The first launch builds the native libraries in `pocket/build/graphics/`.
Later launches reuse the build. Close the window to quit.

## Controls

Use the desktop menu to open applications. Drag a window by its title bar and
resize it at its border. Open Help for keyboard controls.

In Surface Room, use the movement controls shown in Help. G toggles the target
game, R resets it, and Escape releases the pointer.

For font choices, select `--font-mode smooth`, `crisp`, or `console` through
`EXTRA`. For example:

```sh
make gui EXTRA='--font-mode console'
```

### UW ground survey and regional terrain streaming

Run `make uw-terrain` from the repository root to open the bundled UW Quad pilot.
The target prepares Sound terrain, uses the managed Python environment, and builds
the native SDL/OpenGL frontend. On Debian install the desktop packages above and
`python3-venv`. OpenGL comes from SDL and the system graphics driver.

Run `make terrain-stream` to try regional 10 m terrain on demand. It starts at
UW. Set `OUTING=tacoma-car`, for example, to start elsewhere. A background worker
requests the current 1.28 km window and caches its elevation. Install GDAL
(`gdal-bin` on Debian) for windowed USGS GeoTIFF reads. Inside the UW survey footprint it also reads local 1 m windows from the
public King County survey on demand. The Mac target prepares
GDAL through Homebrew. Without GDAL the online medium layer uses the USGS export
service. A failed request leaves the existing terrain available and retries later.

`TERRAIN_CACHE_MIB` sets the shared compressed elevation cache budget (default
512 MiB). Imagery, the base map, and independently installed surveys use separate
storage. To keep detailed areas offline, point `TERRAIN_FINE_DEM` at a local
georeferenced bare-earth GeoTIFF or GDAL VRT with heights in metres:

```sh
make terrain-stream TERRAIN_FINE_DEM=/absolute/path/to/survey.tif
```

For many survey tiles, put compatible same-CRS metre-elevation GeoTIFFs in a
directory and run `make terrain-index TERRAIN_DIR=/absolute/path/to/surveys`.
Pass the resulting `terrain.vrt` as `TERRAIN_FINE_DEM`. This indexes the files
in place. The worker reads a 128 m fine window at 1 m spacing where the survey
has data. The same index works for a park or a region-sized archive. Source
files stay on disk and are independent of cache eviction. Use
`TERRAIN_MEDIUM_DEM=/absolute/path/to/medium.vrt` for local 10 m coverage as well.

### Comparing flight performance

Run `make terrain-profile` with an installed Sound pack. It flies the same
180 camera positions over Seattle twice using local imagery, first with
regional terrain and then with survey windows. Each pass reports first-draw
time, average FPS after the first draw, frame intervals and draw times in milliseconds, plus the number of
frames with a survey resident. The route crosses multiple streaming cells
at cruise speed and slows for the last 60 frames to exercise the 1 m window.
`tile_uploads` counts newly uploaded scenery buffers. `reactivated_tiles`
counts previously hidden buffers drawn again from GPU memory and is included in
`tile_reuses`. Hidden tile vertices can occupy up to 8 MiB on desktop or 4 MiB
on Termux, within the existing 98 GPU slots.
Use `TERRAIN_PACK=/absolute/path` for a custom pack. Compare repeated runs on
the same hardware and window size because filesystem and driver caches affect
the first pass. For an offline baseline without the survey pack, run
`make terrain-profile EXTRA="--mode regional"` on a prepared game install.
For two downtown laps at the seaplane's 38 m/s cruise speed, run
`make terrain-profile EXTRA="--mode survey --route downtown-orbit --realtime"`.
The fixed-step orbit advances 36 m per frame and stresses streaming at a speed
that depends on the renderer. Both runs report the first frame with local city
coverage and the longest consecutive run of frames without it. On orbit routes,
the profiler also monitors nine fixed ground positions. It reports the largest
height change at those positions across published surfaces and
how many terrain updates moved any of them by more than 10 cm.

On macOS the flight cache can keep up to 128 MiB of generated city mesh data
and 64 MiB of inactive GPU buffers for return flights. It fills as you explore.
The renderer draws only visible tiles. The limits cover mesh payloads. Active
draw buffers, collision indices, Python objects and other game resources use
additional memory. Other desktop builds can select this policy with
`POCKET_FLIGHT_CACHE=large`. Set `POCKET_FLIGHT_CACHE=standard` for the
24 MiB mesh and 8 MiB inactive GPU budgets. Termux uses 8 MiB and 4 MiB.

To compare on the same laptop, run both commands from the repository root.

```sh
POCKET_FLIGHT_CACHE=standard make terrain-profile EXTRA="--mode survey --route downtown-orbit --orbit-radius 1600"
POCKET_FLIGHT_CACHE=large make terrain-profile EXTRA="--mode survey --route downtown-orbit --orbit-radius 1600"
```

Each run flies two 1.6 km radius laps and reports builds, uploads, frame times
and local scenery coverage per lap. Peak process RSS includes the rest of the
game. GPU buffer bytes are reported separately and may share physical memory
with the process on an integrated GPU.

For the southbound I-5 flight from Seattle to Tacoma, run
`make terrain-profile EXTRA="--mode survey --route tacoma-i5"`. The route advances
32 m per frame. Whenever the published ground changes, the profiler compares the
same points on the route up to 1.5 km ahead. It reports the largest change, its
coordinates, distance ahead, and elevations before and after.

Seattle–Tacoma flights use the locally prepared adaptive ground mesh when installed. Without it they use the local regular overview or the base elevation grid.
Local photographs within its coverage follow the baked triangles. Streets,
buildings and bridge approaches keep their elevations as photographs change.
Freeway lane dashes stay visible during cruise, including on elevated decks.
Local street dashes and crosswalks appear on approach. For comparison with the regular overview, set
`POCKET_ADAPTIVE_LOWLANDS=0`. The profiler counts cruise frames with a local
photograph on the baked mesh as `baked_flight_photo_frames`.

With a survey pack, aircraft below 75 m AGL at 21 m/s or slower switch to
the 10 m approach grid and can load a 1 m window where available. Ground
roll also selects the approach grid. The wider exit band keeps detail through
small changes in altitude and speed. Beyond the baked region, aircraft use a
2.48 km window from the installed medium DEM during low-altitude cruise.
Pass `--trace /tmp/downtown-orbit.json` to the profiler to inspect
individual draw, presentation and full Python collection times.

On Termux the profile and live survey launcher use the same Termux:X11 display
and graphics driver selection as the mobile launcher. Check the reported renderer
and viewport before comparing results.

Low flights with online Aerial terrain overlap the 1 km photos in the
direction of travel. Free flight can also fill gaps between mapped woodlands
with [ESA WorldCover tree cover](../README.md). A background worker uses
GDAL to cache the current block and nearby blocks. The full
`make terrain-download` installer prepares this cover for offline use.
Offline playback reads existing blocks and makes no tree-cover requests.

The aerial photograph supplies ground color. The USGS 3DEP elevation
grids supply terrain heights. The 1 m bare-earth layer is used for close
survey detail where available. Tree crowns and heights are generated
separately from mapped attributes and regional vegetation profiles.

### Downloading a region for offline play

For 1 m terrain as you explore, run `make terrain-on-demand` from the repo
root. Once the overview is prepared, the game opens while the installer fetches
regional imagery, medium elevation, and the survey catalog. Each finished layer
becomes available during play. With an installer already running, use
`make terrain-live` to launch the game alongside it. Near the ground, the game downloads a missing USGS survey tile
in the background and keeps it in the pack. Typical 1 m source tiles cover
about 10 by 10 km. Crossing into a new survey can transfer hundreds of MB.
Later windows in the same tile read from disk. `make terrain-offline` uses
the installed tiles and falls back to medium terrain in unvisited areas.

The installer runs up to eight aerial jobs and two elevation jobs in parallel.
Set `TERRAIN_AERIAL_JOBS=12` on the Make command to increase image concurrency,
or adjust `TERRAIN_ELEVATION_JOBS` for the larger elevation transfers. Restarting
in the same pack directory skips every completed tile.

Both modes share files with the full installer. Previously cached exact 1 m
windows can satisfy on-demand reads. If you already downloaded original USGS
GeoTIFFs elsewhere, set `TERRAIN_SOURCE_DIR` to their directory to reuse files
with matching USGS filenames. Aerial imports can reuse matching 2048 px flight
cache tiles. Smaller images and different footprints provide different coverage.

To install all available fine surveys before playing, run:

```sh
make terrain-download
make terrain-offline OUTING=tacoma-car
```

The default area is the full Puget Sound game grid (roughly 100 by 120 km).
The installer saves USGS 3DEP elevation at about 10 m spacing, the available
1 m bare-earth surveys, and National Map aerial imagery at 4 game metres per
pixel. GDAL builds with LERC_DEFLATE allow at most 10 cm elevation error per
source sample. Other builds use lossless DEFLATE, LZW, or uncompressed TIFFs,
depending on the installed GeoTIFF driver.
Survey coverage and compression determine the installed size. Network transfer
can be substantially larger because the installer reads the original GeoTIFFs.

The pack lives in `$XDG_DATA_HOME/pocket/terrain-pack` (normally
`~/.local/share/pocket/terrain-pack`). To use a larger drive, pass the same
`TERRAIN_PACK=/absolute/path` to both commands. Use `TERRAIN_AREA=uw` on both
for a smaller installation around the Quad. Interrupted downloads resume at
tile boundaries. Completed tiles stay on disk and are shared between areas.
The installer also prepares the regional overview in Pocket's user data.

High sets rendering quality. Local photo detail depends on coverage. In
Aerial mode, a missing survey photo can use nearby cached 8 km photos,
including across tile boundaries. A missing local photo can use the
regional overview where it covers the tile. Drawn terrain remains available
when photos are missing. In a terrain profile trace, look for **Resolve
survey backdrop**, **Sample regional overview** and **Paint drawn terrain**
to see when workers fall back.

Ordinary desktop launches also select the last successfully installed pack.
The offline launcher reads nearby raster windows from the pack as you travel.
Terrain and aerial imagery need no network during play. Outside fine survey
coverage the coarser terrain stays visible. Other Pocket services have their
own connectivity settings.

## Local scenery

See [Contributing a town](TOWNS.md) to generate buildings, neighborhood styles and vehicle services from an OpenStreetMap extract or add a small feature-specific detail.


### Occupation data

The occupation catalog and service jobs use [O*NET® 31.0 Database](https://www.onetcenter.org/database.html)
information from the U.S. Department of Labor, Employment and Training
Administration (USDOL/ETA), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
O*NET® is a trademark of USDOL/ETA. Pocket uses occupation names, adapts job titles, and
maps work activities to in-game actions. USDOL/ETA has not approved, endorsed,
or tested these modifications. Pay, progression, staffing, and business
openings are fictional.

The 1,016 catalog rows contain the occupation code, official title, short
role, wage source code, three hourly rates in cents and up to two common
activity IDs. The activity ranking counts task links. Roles without enough
links use assignment review and logging. Residents draw a stable role from
the occupations associated with their workplace. Neighborhood memory stores
a code, so conversations and the office staff listing can use the same role.

Ordinary jobs use [BLS May 2025 national OEWS](https://www.bls.gov/oes/tables.htm)
hourly wages. Fixed jobs use the median. Tiered shifts use the 25th, 50th
and 75th percentiles. Of 1,016 occupations, 904 match a detailed SOC wage
series, 93 use the major group and 19 use all occupations.

In **Pause → Career**, select **Job earnings** to cycle through 1×
(default), 1.5×, 2×, 3× and 5× between assignments. **Wage floor**
cycles through Auto, National (unadjusted BLS), Washington and Seattle.
Auto uses approximate map regions with 2026 hourly minimums of
[$17.13 in Washington](https://www.lni.wa.gov/workers-rights/wages/minimum-wage/)
and [$21.30 in Seattle](https://www.seattle.gov/laborstandards/ordinances/minimum-wage).
It uses National elsewhere. These are game estimates with simplified
boundaries. Pick a region manually near a border. Both selections save
with the career. The multiplier applies after the floor and before rounding.
It leaves reimbursements, shop prices, vehicle sales and prizes unchanged.

Each job credits an estimated amount of work in minutes. These are game
estimates. Time spent waiting or walking in circles does not increase pay.
For instance, HVAC service credits 90 minutes at $29.33/hour, rounded once
to $44 for the entire job. Desk assignments credit one hour. Municipal
routes credit remaining addresses and travel between them. Check the
selected mission or classified ad for the rate and minutes. Meal orders
reimburse ingredients separately. Mayhem prizes and vehicle sales follow
their own rules.

Regenerate from `pocket/` with Python 3 and `openpyxl==3.1.5` for the workbook.
Keep both downloads outside the repository.

* [O*NET 31.0 CSV](https://www.onetcenter.org/dl_files/database/db_31_0_csv.zip)
  SHA-256 `55033fc68b4c13ec23e7f74dc6378660f6e854e75d55d6e333ae0a761d3987cd`
* [BLS national workbook](https://www.bls.gov/oes/special-requests/oesm25nat.zip)
  SHA-256 `b5855a37f3e03e779f6fbf173d3bbc94aeeff33426aef32fa95ce6d025bab1af`

```sh
python3 tools/compile_occupations.py /path/to/db_31_0_csv.zip > /tmp/occupations.py
diff -u graphics/pnw/occupations.py /tmp/occupations.py
python3 tools/compile_occupations.py /path/to/db_31_0_csv.zip /path/to/oesm25nat.zip > /tmp/occupations.tsv
diff -u graphics/assets/occupations.tsv /tmp/occupations.tsv
```

Review changes before replacing the catalog. The tool joins occupations to
task IDs and detailed work activities. To add a role, associate its occupation
code with venue kinds and an ordered set of candidate activities in the
compiler. Reuse the station bindings in `pnw/service_work.py`. Add fixtures
and interactions for any new actions before enabling a role. Keep the source
archive outside the repository. Ordinary builds and gameplay work offline.

### Inspect the map tags

From `pocket/`, with osmium-tool installed, run the following on a local
OpenStreetMap extract. Attribute counts describe tags on the same object.
A building can have multiple roles, and a tenant mapped as a separate
point will have its own tags. Counts include overlaps.

```sh
python3 tools/osm_inventory.py region.osm.pbf --keys keys.csv --attributes attributes.csv > categories.csv
```

The key index includes every key. The category report groups common
feature keys by value, and groups unusual values under `(other)`. The
attribute file covers all co-occurring keys, including rare ones.
These are source inventories. They do not indicate renderer support.
Credit [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
when sharing results (ODbL).

Run `make regional-scenery` once per installation after updating. The target
reuses the cached extract and skips current packs. For custom packs, run
`python3 tools/prepare_region.py --region area.osm.pbf --output new.sqlite`
from `pocket` and point `POCKET_REGION_SCENERY` at the new file.
The default pack covers Puget Sound and the surrounding region. Road trips
outside its bounds build versioned corridor packs from the routing extract.
Use a PBF covering the drive. Version 33 uses the same importer for every
region. Launch still accepts older compatible packs. Building height
includes the roof. Floor count excludes the roof. Without surveyed heights,
floor spacing varies with use, and the footprint sets the roof span. The
same profile drives shells, collision geometry, glazing and fitted apartment
floors. An explicit tenant takes priority over a building-type lobby.

The importer joins mapped building parts to the smallest matching outline
and keeps measured free-standing parts. Fitted homes and warehouses keep
their specialized interiors. Generic street and skyline meshes share
a generated base and a bounded set of upper volumes. Ground-floor room
and corridor boundaries constrain retail depth. Mapped stairs and elevators
allow upper rooms in shorter buildings when clearance permits. Furnishings,
stairs and room layouts remain procedural.

Mapped opening hours govern counter service, nearby shifts, commutes and
delivery offers. Supported rules include weekday ranges, split shifts,
overnight service, closed days and `24/7`. Dynamic time starts at noon on
Monday. Use **12-minute cycle** to watch nearby residents commute.
The game pairs local homes and employers along mapped footways, checks
door approaches against loaded walls and reuses resident identities on
shift. Named local residents keep their saved workplaces. Alongside them,
a low-priority process pairs mapped homes with nearby employers on the
connected two-way street network. It groups addressed curbs into runs of
two to eight stops. Streets get a weekly collection and sweeping every
other week. Local relief shifts remain available between scheduled runs. A crossing without
a shared road node doesn't count as a turn.

The timetable builds automatically, starting with nearby districts. It
resumes after interruption and reuses the cache under
`$XDG_CACHE_HOME/pocket/rainier-walk` (by default under `~/.cache`).
Changing the source pack's path, size or modification time starts a new
cache. The source map stays read-only. Distant trips use clock time,
nominal speeds and pickup times. They don't simulate traffic or signals.

During ground travel a worker samples the surrounding nine tiles every
two seconds when there is space. At most one scheduled vehicle enters
the simulation per frame. High allows up to 12 timetable commuters,
with two additional slots for known residents, and eight municipal
vehicles including relief trucks. Other profiles use six plus two and
four respectively. Full street simulation runs within 400 m for trucks
and 480 m for commuters. Commuters draw within 350 m. Unclaimed scheduled
vehicles beyond 600 m can return to timetable simulation. A truck you're
working with stays assigned.
Fixed lighting presets freeze the clock on Monday. Unknown rules keep the default
schedule. Emergency care remains available. An accepted delivery can still
be dropped off after closing.

From `pocket`, compare a pack to its original extract or audit several packs.

```sh
python3 tools/scenery_coverage.py --source area.osm.pbf new.sqlite
python3 tools/scenery_coverage.py town.sqlite city.sqlite
```

The report counts features eligible for rendering and gameplay. Visibility
also depends on distance, available space and mesh budgets. Raw OSM tags
can overlap or span multiple polygons. Indoor counts include stairs and
lifts. Service estimates classify each building center once, with priority
given to surveyed wires. They measure potential coverage in the game.

Installed desktop driving surveys and distant building shells are prepared
on demand. Workers reuse them across launches in
`$XDG_CACHE_HOME/pocket/rainier-walk/scenery.sqlite` (under `~/.cache` when
unset). The cache keeps up to 128 MiB of compressed tile data. It is
disposable and needs no preparation command. A changed regional pack or
survey invalidates the corresponding data. Roads still join the current
parent elevation grid and bridge network at load time. Cached shells
are checked against the current ground before use. Lighting and living
actors are computed separately.

When driving with a route, the desktop street survey worker follows the
lane through upcoming turns. It can prepare one window while stopped at
a light. The renderer waits for the actual crossing and a matching street
mesh before switching surfaces. Where parallel roads meet a cross street,
the coarse grade fit resists raising the junction above its surveyed level.

Along shorelines, a positive map layer alone can describe a roof over
water. Where there is no street below, the renderer can show covered
moorage with piles and floats. Older scenery packs cannot distinguish a
measured five-meter clearance from the old layer default. Newly baked
packs mark that explicit measurement.

On High, driving and flying load lightweight shells ahead of the camera.
High desktop quality or a large flight cache reserves up to 12,000 extra
vertices per district for mapped buildings and another 12,000 for
compact shells of buildings that would otherwise be omitted. Driving,
flight and distant skyline views use the same selection. On High, the
initial flight view fills in from the center as each outer district
becomes ready and matches the current ground. The outer street ring can reuse
unchanged district meshes and collision data across survey updates.
Low quality and Termux keep the smaller selection.
Aircraft can see a deeper ring with increasing altitude and speed. Termux
limits these extra requests to 12 cells. The renderer holds the old and new
versions of a district in spare GPU slots and dissolves between them over
360 ms. Each frame advances the dissolve by at most 60 ms so a hitch
cannot skip the transition. If a pair cannot fit, the current mesh takes
priority. Gameplay uses
the current collision snapshot throughout the visual transition. A pending
elevation change keeps the previous skyline until the replacement arrives.
Light frames can preload one upcoming district within a 1 MiB upload budget.
After startup, staged aerial imagery shares a 2 MiB upload budget per
frame across terrain layers. The old terrain stays visible until its
replacement is ready. Above 120 m, dense traffic can shrink the simulation
radius to keep a buffer around the nearest aircraft-visible vehicles.
The moving Auto resolution policy also applies during flight.

### Restore power

On the regional map, choose **Pause → Time of day → Night** and **Weather →
Downpour** near accessible buildings on a serviced street. After eight seconds
the game looks for a local outage with two usable front approaches. Where
too few doors are available, two affected streetlights along the same
walking path can serve as inspection points. Each eligible
section can trip once per downpour, at least 35 seconds apart. On foot, open **Pause →
Missions → Restore power**. Use **Action** or **E** to meet the crew, check
on neighbors or street lighting and return to confirm service. Residents
at visited homes can remember the favor. The newspaper reports active
outages and recent repairs. Ordinary play includes weather calls. Only
Mayhem permits deliberate damage, and kid mode overrides it.

On a suitable mapped street a utility truck approaches the curb, parks,
and the worker walks to the meeting point. Wait for **Meet line crew**
before pressing **E**. The worker returns to the truck after repair. If the
street is inaccessible or traffic blocks the approach, the crew meets you
on foot. The driving simulation covers the final block near the appointment.

Up to eight local incidents can run independently. Crews clear an unanswered fault after
two simulation minutes. Taking the job extends the deadline to five minutes
from the fault. Abandoning the job restores the original deadline.
Each call has a separate crew, repair and payout. A repair leaves overlapping
faults active. Equipped facilities run on reserve for 75 seconds. Losing an
exchange interrupts network services such as self-checkout in a fictional
512 m district. Staffed registers can still work where power remains.
The snapshot follows mapped wire endpoints across tile boundaries and
estimates service from the nearest span within 45 m. Connected spans within
roughly 180 m along the line form a playable section. This approximates
local service. When no surveyed span is close, the game can instead follow
a separate graph along local streets. Crossings require a shared endpoint.
This is a fictional network, including the local water pressure loss that
affects kitchens and some businesses after 45 seconds without power.
An isolated fault can still affect its own building. Tagged solar
streetlights and generated solar garden lights stay independent.
