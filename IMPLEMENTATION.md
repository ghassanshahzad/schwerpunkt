# Technical implementation plan

## Boundaries

The Python standard-library engine is independent of the UI. JSON is used for
scenarios, saved state, observations and orders. The browser is a thin client
served by a localhost HTTP server. No package manager, API key, cloud service,
or build step is needed. This replaces the tentative TypeScript stack because
the current development environment lacks Node.js; Python is directly testable
and preserves the engine/UI separation.

- `wargame/engine.py`: state, axial geometry, pathfinding, validated orders,
  seeded WEGO ticks, contact/engagements, fog of war, scoring and local opponent.
- `wargame/campaign.py` handles the optional calendar, day and night travel,
  scheduled reinforcements and side-specific arrival notices.
- `wargame/breakout.py` handles exit orders, passage queues and points.
  `wargame/march.py` applies `column_ticks` to successful friendly road
  moves before the next tick. Road reservations remain private in saves.
  `wargame/pursuit.py` assigns columns and road guards from friendly reports.
- `wargame/planning.py` drafts separated routes for selected pairs or corps.
  Every proposed route passes ordinary order preview and validation.
- `wargame/operations.py` keeps doctrine and objectives in the private save.
  A side-filtered view drives each new plan at the planning boundary.
- `wargame/supply.py` computes delivery and estimated routes separately.
  Only estimated routes enter friendly observations and replay frames.
  The per-turn routing cache is transient. Optional relief checks use the
  last delivery of a scheduled turn and persist separately from territorial VP.
- `wargame/server.py`: localhost adapter, filtered observations, order/session
  actions, scenario loading, saves and restore.
- `web/`: original canvas hex map and controls, no external dependencies.
- `scenarios/`: standalone JSON scenario data.
- `tests/`: deterministic unit and integration tests.
- `README.md`: launch and player/agent workflow.

## Original prototype milestones

See [the current roadmap](ROADMAP.md) for the six development stages.

1. Runnable vertical slice: terrain map, divisions, HQs, orders, resolution,
   persistent engagements, turn reports, scenario scoring and save/restore.
2. Play against a local baseline, hotseat, or an external LLM using JSON. The
   external model must receive only its observation, not the full save.
3. Test fixed seeds, collision cases, fog-of-war leakage, invalid orders and
   save/reload reproducibility. Playtest rules before deepening the simulation.
4. Expand intelligence/reconnaissance, headquarters and supply; implement
   delegated formation missions using validated direct orders.
5. Research and author an original historical Ulm scenario, calibrate movement
   and combat, and add scenario tooling.

## Architecture invariants

- The engine is authoritative. Clients submit orders, not state changes.
- Only friendly units and side-visible contact reports enter the observation.
- Both sides use the same order schema; orders are validated atomically.
- Game resolution is seeded and reproducible given the same state and orders.
- Save files are full private state; do not give them to an opposing LLM.
- Rules and scenario data are separate. Keep features small, tested, and reversible.

The optional `breakout` object names a `side`, positive integer `points`
and distinct passable map-edge `exits` with `q`, `r` and `name`. An
`exit` order uses the march packet and targets one of these roads.
After tick-start interception and control changes, instant exits enter
the private `escaped` roster. If `passage_ticks` is positive, one formation
per exit works from the interval after arrival. Prioritise the most work
already done, breaking ties by ID. The counter stays on the board until
the last interval. No replanning is necessary between turns. The public setup names both roads and
stakes. Only the owning side sees `evacuation` and its log. The fraction
saved uses all assigned regular maximum strength, including pending and
lost units. Round to tenths and give the remainder to containment.

An optional `posts` list in `relief` supplies an objective per scheduled
turn. The first must match `target`. Both the resolution check and the
local planner use `supply.next_mission`. The AI weights imminent stations
in a private copy of the objectives. Final flag values stay unchanged.

A breakout may also use a `relief` schedule with `kind` set to `train`.
It reuses Veyr's supply checks, friendly receipts and end-of-turn timing.
Only a regular capable of holding ground at the target can dispatch a
train. A flag or stored supplies alone do not qualify. `endings.bounds`
credits settled points to their respective sides and gives each upper
bound the benefit of all future trains.

Scenarios with `endurance: true` use half-hour ticks. A regular movement
packet can specify `forced: true`. Preview with `compare_pace: true`
to receive an additional `forced_estimate`. The forecast uses friendly
bridge knowledge and excludes traffic. Resolution stores `step_work`
until the step finishes. `straggling` is a percentage of surviving
strength, deducted permanently only at departure. It cannot increase
the strength ceiling used in early endings.

## Bridges

`wargame/bridges.py` handles a scenario's optional `bridges` object with
`sites`, `cut_ticks` and `repair_ticks`. One interval of work consumes
one normal tick or half a tick at night. Demolition progress belongs to
the division. Restoration progress persists on the bridge. A `demolish`
or `repair` order requires a target next to the infantry and no path.
Resolve arrivals and contact before work. A newly reopened bridge can
supply troops that interval and admit traffic from the next interval.

Only `bridge_reports[side]` feeds crossing reports, planning times and
estimated links. Unknown sites have no `remaining` value. Zero means
reported open. The transient supply cache includes blocked crossings in
its key. Only movement, retreat, reinforcement entry and delivery consult
the private `bridge_damage` record. Unmarked fords are unchanged.

A scenario can opt into faster mounted road movement with
`cavalry_road_ticks: 2`. The default is 3. Unit-aware A* uses the same
lower bound and step cost as march resolution, order timing, route previews
and pursuit planning. Supply uses the standard cost. The browser can
restore a save made before the mounted setting was introduced. Existing
counter locations in that save take precedence over a new deployment.

The optional boolean `early_end` enables `wargame/endings.py` at turn
boundaries. The public `outcome` holds the reason and winning side, with
null for a draw. Older ended saves can have only `result`. Concession is
a planning action requiring the side and current turn in the browser API.
No resolution or new replay occurs. Validate deliveries only through the
last completed turn when restoring a conceded operation.

`rally: true` turns on `wargame/rally.py`. Broken units retain identity
in the private save. The owning observation and replay include condition,
support and any pending flight. Surrender zeroes strength. Only a current
or remembered report of visible flight can set `retreating` on a contact.
The observer never receives exact enemy states, reasons or prisoner totals.
The local opponent omits rallying units from its mobile pool.

## Period data

`rulesets.resolve` accepts only installed JSON basenames. The option list
separates rule defaults from historical content. Resolution occurs at scenario
load and new-game creation. Save validation uses the expanded state so an
existing game can run without re-reading profile files. Preserve existing
profiles when changing behaviour and give new editions a distinct identifier.

Profile v2 adds physical travel. Profiles can extend an installed parent.
Inheritance replaces entire top-level options, including nested tables.
The travel table supplies daylight minutes per kilometre. A* and resolution
use the same edge costs. Fatigue and forcing change step work at departure.
The preview and resolver carry unused work to the following step and
apply light changes on the actual interval. Half-hour intervals limit
resolution to one hex per tick. `range_ticks` on older maps represents
a third of a standard road hex per point. The scaled network retains the
original reach by multiplying that range by the current foot road cost / 3.

## Freight

The optional v3 `logistics` object is data. Physical links, observations and
mission checks live in supply.py. Stock flows and capacity allocation live
in logistics.py. A tick charges one activity for each surviving combat
unit. Combat supersedes movement and engineering. Only actual work is
charged during execution. March estimates assume continuous movement.

Start from shortest paths within the existing reach. For overloaded
resources try a shortest route avoiding the bottleneck. Reassign one
whole column at a time when aggregate squared excess falls, prioritising
use over refill. This bounded heuristic does not guarantee an optimal
flow. Ration on the chosen routes by raising all fill fractions equally
until each saturated resource freezes its users. Reallocate residual
capacity along unaffected branches. Repeat for replenishment.

A route consumes depot dispatch weighted by distance and each undirected
edge on the way, plus each crossing once. The current network is renewed
each resolution. Its caches distinguish blockers, source, avoided link and
demand. Only receipts and use are stored on the unit. The selected routes
and limiting locations in an observation come from a second calculation
with side-visible contacts and reported bridge damage. Never publish the
private dispatch tree. The previous profiles keep their original stock rules.

The browser sends one list of movement orders to `/api/preview-group`.
The headless forecast calls the regular route preview, then runs two
simultaneous demand estimates at each available pace on copies of friendly
formations. Only current visible opposition and reported bridge damage
enter the calculation. Engaged units and stationary exits stay in place.
A forecast never reserves transport or changes orders.

Supply reach is measured in road-equivalent kilometres for new content.
Convert `supply.range_km` to daylight movement ticks at the profile's road
rate for tracing. Legacy `range_ticks` retains three units per road hex.
Actual distance hauled is the length of the route in kilometres, independent
of its terrain cost. Run `python3 -m unittest tests.test_corridors -v` to
compare the two-road fixture at 4 and 6 km per hex.

### Local capacity

With a freight model, a scenario can include a `limits` list inside
`supply`. This illustrative fragment assumes matching sites on the map.

```json
"limits": [
  {"kind":"depot","at":[0,0],"capacity":36},
  {"kind":"road","at":[1,0],"to":[2,0],"capacity":12},
  {"kind":"crossing","at":[3,0],"capacity":5},
  {"kind":"track","at":[1,1],"to":[2,1],"capacity":4}
]
```

Capacity is in transport loads per hour. Depot and crossing entries
identify a supply source and a ford tile respectively. A track is a
passable step off the road network. Segment limits apply both ways.
Choose positive numbers and specify each location once per kind. The
dispatcher checks alternatives even for a single formation when an
exception constrains it. These ratings are public and remain fixed.
Damage can close a crossing regardless of its rating.

### Versioned saves

At startup the server expands each installed map against its current
profile and each ancestor. The original map overrides are applied anew
at every level, including when a child replaces a parent table. A save
must match one of these expansions. A pre-profile map is checked against
the oldest edition with its identifier removed. Loading a save never
reads a filename from its contents. Retain ancestor files for later
server restarts. The format does not migrate changed map geography.

The independent slow-column fixture in `tests/test_rulesets.py` exercises
two editions with different march speeds and a shared scenario override.
It also checks an exact seven-hour arrival with thirds of a tick per step.
At a tick boundary, preview and execution ignore numeric discrepancies
within 0.0000001 ticks from summing rounded rates.

### Objective stores

Maps with freight may set a top-level `stores` list. Each entry has
`q`, `r`, `side` and an initial positive integer `loads` at an objective.
The live inventory is keyed by objective coordinates in the game state.
After network dispatch, share local loads proportionally by unmet
demand weighted for strength and arm. Never debit the cached network
plan. Only delivery spends loads, and enemy control erases remaining
stock. Estimates use local stores only when a friendly garrison is
present to report them. The scenario field stays out of observations.
An older map save without stores continues without them.

### Crossing guards

The optional `crossing_guard` object sets minutes, minimum cohesion and
maximum fatigue. In `guards.py`, recall a guard if a regular assault
reaches its own position. Resolve direct contacts before looking for
an unengaged infantry guard next to a vacant ford. Break simultaneous
ties by crossing coordinate, highest cohesion, lowest fatigue and ID.
Use one guard per contact. Keep its ID in the private engagement and
expose only friendly readiness. Resolve ordinary fighting, supply,
probe disengagement and losses. No remote occupation or transfer of control.

### Reserves

A positive integer `reserve_ticks` enables `reserve` in `rules.order_types`.
The order holds a validated route, trigger and zero progress. Reported
contacts and engagements involving own troops are evaluated at the start
of each interval, based on the last observation. No detection is inferred
from an enemy order, a supply failure or a stale contact. Release changes
the order to a normal march with `relieving`, records the owning side's
event, and adds mobilisation to current HQ delay. Response may span turns.
The route preview includes those delays as if alerted now. Group previews
compare the same simultaneous transport demand as normal marches. While
waiting the real stock calculation charges rest. On arrival the formation
begins preparing its destination on the next quiet interval.

### River operations and deadlines

`river_ops.banks` removes ford tiles, flood-fills passable land and
groups one-hex crossings by the components they connect. A bridge on
a river that can be walked around is left to ordinary pathfinding.
`refresh_plans` records an optional private passage, including previous
distance, friendly progress and consecutive stalled turns. Recomputing
the same turn must not count another stall. Save validation checks the
record. Observations never include the other commander's plan.

`local_orders` allocates mobile troops after contact, mandatory
garrisons, pursuit and recovery. `dispatches.columns` uses the public
sequence of posts, while `river_ops.assignments` handles the remaining
troops. Both use friendly route previews and reported bridge damage.
A retained route is represented by a null assignment so a new command
delay does not restart each turn. The two trial runners accept
`--baseline-ai` to bypass the additional assignments on the same ruleset.
The switch is for comparisons and has no effect on manual orders.

The receiving army uses `dispatches.defence_schedule` to exclude elapsed
checks. A live sequence temporarily replaces ordinary reserve staging.
`protect` assigns only available mobile units and counts existing claims
against stacking. It budgets enough time to arrive by at least one check
at that station using the ordinary march forecast. A reserve within one
turn of a quiet, occupied future post watches on approach when supported
by the ruleset. Earlier editions march. Static relief targets, breakout
and emergency resupply remain with the existing planners.

### Field depots

The optional `field_depot` profile requires freight and physical travel.
It defines initial `loads`, `handling_minutes` per end, `range_km` in
equivalent road distance and `dispatch` in transport loads per hour.
`depots.py` owns the private per-side balance, route, progress and pending
change. `/api/preview-depot` takes `side` and a `depot` instruction.
A stage instruction goes through `/api/import` in the ordinary turn
packet, alongside any counter orders. Validate all before applying any.

Advance after combat at the supply boundary. Check occupation before
moving, then interdiction at the present position and next step. Drop
partial edge progress when replotting. Track packing and unloading as
distinct jobs. Carry fractional work across uninterrupted travel.
Unloading completes before the first issue. A convoy never repairs a
bridge. Current enemy sightings and reported damage alone inform preview.

`Network._tree` separates range-limited field routes from permanent links.
Keep the cached primary dispatch immutable. Copy its rates and read its
unused transport capacities for the local calculation. Apply fixed stores
first. The remaining gaps share field transport, link capacities and a
finite inventory resource. The last debit charges goods by strength and
arm. Round-trip distance affects dispatch effort only. Preview, planning,
replay and reinforcement link checks never spend loads. Opening a cache
does not set `in_supply`. Require remaining plus used plus lost to equal
the initial balance in every save.

The v6 profile is enabled on both Ulm maps. The browser uses the same
packet interface as external commanders. The server adds a projected
coverage area to depot previews. An active field depot also reports
coverage for its present or intended site and time still needed assuming
clear passage. Use the current frame's light and remaining step work in
replay. Clear sighting fields when replacing a live view with a past
frame. The UI never reconstructs unseen depot positions.

### Shared queues

The v7 `road_use` table gives fractions of physical capacity held by a
division and by wagons. With `column_ticks` below two the queue is off.
The four-field traffic record and original countdown stay unchanged for
older editions. New records add kind as their last field. They include
the passage interval, decrement before the next movement and can persist
across turns. Key a road queue by side and direction. Key a crossing
entrance by side and destination, including an approach without a road.

`traffic.resources` reserves the largest applicable share on each affected
link and crossing. Opposite movements do not multiply that charge. Reduce
local ratings before calculating detours and allocation. Include the
affected resources and fractions in the dispatch cache key. Use residual
capacities for distribution from a field depot. Actual issue includes
the present interval. Prospective reports and replay show intervals
remaining after it. Never expose the other army's queue records.

### Quartermaster and field orders

`quartermaster.advise` is a read-only query. The player uses the current
friendly orders. The local commander passes proposed orders before sealing
the turn. A continuing march uses its remaining path and wait directly.
The estimate takes the intended destination within two turns, otherwise
the first turn's stop. Stop short of a reported enemy. For a withdrawal
off map, use only the first turn's halt and exclude departures within it.

Rebuild the freight tree with current contacts, projected friendly screens
and reported repairs. Pass `site=None` to `Network.plan` to isolate ordinary
dispatch and fixed stores. Pass a hex to try the actual local allocator at
that site. Both modes reject spending. Omitting the argument uses the live
depot. Rank potential battle issues along the roads back from shortages,
accounting for opening time and exposure. Skip exits, reject an unscreened
site near contact and require a material improvement before relocating.
Use the normal wagon preview to test a detour after a reported blockage.

`POST /api/depot-advice` takes a side and returns null or a proposal with
an order and reason. Shortfall proposals include formations and loads per
hour. The client still needs to preview and submit a chosen order.
`engine.local_packet` combines formation and optional depot orders for the
browser and file opponents. `local_orders` alone remains available for
formation-only trials. Only an observed open depot without a nearby guard
can draw a spare column away on a short raid. This assignment yields to
urgent defence, resupply and breakout tasks.

### Replacement routes

With `couriers`, keep the executable order in `unit.order` and a delayed
route change in `unit.courier`. The latter contains the origin and the
validated order including its countdown. Process after movement and
before combat. Check for contact before delivery. A departed unit drops
its message. A local order clears the change. Only the issuing side sees
the instruction and receipt. Revalidate the saved route from its origin.

Preview returns `path` for resubmission and optionally `movement` for
drawing the combined march plus `receipt` for the estimated junction.
Recalculate from the actual counter on delivery. Reuse the normal
route finder and the owner's bridge reports. Preserve explicit waypoints.

### Scout reports

The optional `scout_reports` rule stores side-specific snapshots and due
ticks in private `scout_mail`. Never project queue contents or enemy IDs
into an observation. Allocate the public contact number on delivery.
Use a continuous tick count so the last frame and next planning boundary
do not age a report twice. A newer sighting takes precedence. An immediate
recheck can suppress a queued position already known to be vacant.

The delivered map is shared by players and operational planners. A
`current` contact is the latest incoming report for this interval.
`last_seen_turn` and `last_seen_tick` identify the observation.
`received_turn`, `received_tick` and `report_minutes` describe delivery.
Age always runs from observation. Retain local sight for ground features,
objectives, wagons and the immediate resolution of actual encounters.
