# Schwerpunkt — prototype design specification

The [roadmap](ROADMAP.md) defines the release criteria and period boundaries.

## Purpose

An original hex-and-counter operational wargame, centred on manoeuvre, uncertainty,
planning and a credible opponent. It should be historically extensible without
making all historical periods mechanically identical. Simulation depth should
create interesting commander decisions, not unnecessary clerical work.

## Agreed direction

- First ruleset: Napoleonic-era operations. Later candidates include the Seven
  Years' War and American Civil War. The first historical prototype covers the
  closing stage of Ulm. [Its guide](ULM.md) separates evidence and estimates.
- Division is the smallest regular counter. Corps and army headquarters have
  independent counters; divisional HQs are organic. Independent formations are
  permitted. Preserve manual control; optional formation-level delegation may
  later produce the same underlying orders.
- WEGO: both sides independently submit orders, then the engine resolves 12 hours
  in 24 half-hour increments. Orders can persist between turns.
- The initial map scale is 5 km per hex. Scale and timing are scenario data.
- Persistent engagements, not instant combat rolls; a formation is locked in
  contact until disengaged or the engagement resolves.
- FOW is essential: contact reports have timestamps, uncertainty and confidence.
  The same observation interface serves humans and LLMs.
- Historical scenarios have asymmetric weighted objectives; campaigns should
  instead judge operations by consequences for wider strategic interests.
- Clear map-centred UI with NATO-inspired original counters and optional overlays.
- File-based AI integration first, API adapters later. The local rules opponent
  is a test baseline, not the intended intelligent adversary.

## Prototype rules (subject to playtesting)

The scenarios use an original ruleset with experimental calibration.
The fictional *Crossroads* scenario is designed to expose simultaneous movement,
contact, terrain, uncertainty and objective trade-offs without a large OOB.

- Pointy-top axial hexes; terrain-specific travel time, slower river terrain and
  faster road edges. A* pathfinding, optional explicit route via the order file.
- Regular formations stack up to two per hex. HQs do not consume division slots.
  Collision resolution is deterministic; blocked movement waits and retries.
- March, Attack, Probe, Hold, Defend, Withdraw. Orders specify a destination and stance
  (cautious, balanced, aggressive). Paths and progress persist between turns.
- Enemy arrival at the same hex or entry into an occupied enemy hex triggers
  contact. Participants remain on their existing hexes while the engagement
  continues. Neighbouring formations only join through their orders.
- Contact is resolved each tick with fatigue/cohesion, morale and strength
  effects. Retreat and probe disengagement are simplified. HQs are noncombatant
  and evade hostile contact. No tactical weapon details are modelled.
- Own unit state is precise. Enemy observations are approximate and become stale.
  Visibility derives from friendly formations; reports persist across turns.
- Movement, engagements, retreat, reconnaissance and reinforcement of contact
  are recorded in a chronological event log for review.
- Objective scoring uses the last controlling side at scenario end, plus a limited force
  preservation score. Objective values, sides and duration are scenario data.

## Deferred

Historical map and order of battle research; detailed supply, weather and elevation; standing formation missions; subdividing/combining
units; configurable historical rulesets; campaign persistence; scenario editor;
multi-player networking. The prototype is deliberately not
balanced or historically calibrated.

## Retreat playtest rule

A formation leaving a contested hex ranks legal adjacent destinations by
the fewest adjacent threats from enemy divisions currently next to it, then
distance to friendly support, travel cost and coordinates. It may remain
exposed if every exit is threatened. Attackers already outside the contested
hex can break contact in place. This prototype uses local positions only.

## Timed attacks and approach angles (prototype)

Attack orders can specify an integer `attack_tick` within the current turn.
Tick 1 is the end of the first interval. A group uses one order per counter
with the same target and tick. Route costs and existing cooldown must allow
arrival by that tick. Engaged formations cannot schedule attacks. Orders
validate together. Formations move immediately, accumulating progress on
the final edge while waiting outside the destination. Interception still
applies. Late formations continue as ordinary attacks after the planned time.
A common target cannot override stacking restrictions.

Each combat interval, active Attack orders approaching from two adjacent
directions give their side 5% extra power. Directions separated by at least
120 degrees give 15% instead. Use the largest applicable bonus once, after
summing friendly power. Stacked attackers on one approach earn no bonus.
These values are playtest assumptions. Flanking uses geometry without
tracking unit facing. Reports disclose only friendly modifiers and changes.

## Deliberate defence and fatigue (prototype)

Defend is a stationary division order. Each interval starting outside contact
adds its duration to preparation, capped at 240 minutes. Prepared power
multiplies terrain defence by 1 + prepared minutes / 1200 when fighting on
the occupied hex. Reissuing Defend preserves progress. Resolving another order or
retreating clears it. Planning revisions preserve preparation until resolution. Contact freezes preparation.

Fatigue ranges from 0 to 100 and persists across turns. Per 30 minutes,
movement progress adds 1 and fighting adds 3. Both may apply on contact.
Waiting on a completed edge adds no travel fatigue. Outside engagement,
Hold removes 2 and recovers cohesion and morale, while Defend removes 0.5
and provides no cohesion or morale recovery. Fatigue multiplies combat
power by 1 − 0.003 × fatigue. Combat adds fatigue after computing power.
These rates are playtest assumptions. The baseline rests at 75 fatigue or
below 35 cohesion outside combat and prepares when stationed at its goal.

## Crossing playtest · 28 December 2026

These are experimental balance values for Crossroads.

- Divisions advancing from one hex share frontage. Each additional division
  adds 70% of a division of frontage at a ford or 85% elsewhere. The group
  shares the resulting power reduction equally. Occupants retain full power.
- If outnumbered, a side spreads its fire across the larger force. Multiply
  incoming casualties on the larger side by the smaller/larger division
  count ratio. Apply the same scaling to 45% of cohesion loss.
- At four hours of preparation, Defend also reduces casualty and cohesion
  loss by 18% and 6%. Scale these protections with preparation time and
  halve them under flanking pressure. The existing power bonus still applies.
- A flank increases the opponent's cohesion loss by 8% and morale loss by
  50%. Balanced units under flank pressure attempt an orderly withdrawal
  below 29 cohesion. Cautious units attempt it below 48 on any approach.
- Orderly withdrawal costs 3 cohesion. Forced retreat below 25 cohesion
  costs 8. Below 15 cohesion or 24 morale a rout costs 15. Movement resumes
  on the third interval after withdrawal or retreat, or the ninth after rout.
  A formation below 8 strength is removed first.
- At contact end, report cumulative enemy combat losses in broad bands.
  Below 3 strength points is uncertain, below 10 light, below 25 moderate,
  and 25 or more heavy. Figures exclude residual strength lost to removal.
  Incomplete legacy engagements have no estimate. Only private game state
  tracks numeric enemy losses. The report leaves interpretation to the player.

A Probe attempts to disengage after its own second combat interval, even
when reinforcing an older fight. Legacy saves use engagement age for
probes already present when the save was made.

## Zones of control · movement trial

Scenario field `control_delay_ticks` defaults to 1. Set it to 0 to disable.
At completion of a movement step, check the positions at the start of that
interval. Moving between two neighbours of the same living enemy division
costs the delay once, regardless of how many divisions cover the edge.
Headquarters cannot project control. They can be delayed. Withdrawal orders
are exempt, as is entry into an enemy division's occupied hex.

The delay adds no travel fatigue. A scheduled attack can absorb the delay
while waiting or miss its time and continue as ready. Remaining delay
persists with the step across turns and saves. The route estimate assumes
clear passage. Only the moving side sees the actual delay in its event log.

### Regression comparison

Crossroads, seeds 0–99, each case measured after one turn. The pre-trial
combat checkpoint and the new rules produced the same aggregate results
at displayed precision. These attacks enter an occupied objective directly.
Separate movement tests exercise lateral movement and information filtering.

| Case | Blue loss | Red loss | Red gone % | Blue holds % | Fighting % |
|---|---:|---:|---:|---:|---:|
| A | 11.10 | 17.33 | 100 | 100 | 0 |
| B | 10.31 | 17.42 | 100 | 99 | 0 |
| C | 12.63 | 14.96 | 88 | 22 | 12 |
| D | 8.49 | 14.42 | 100 | 100 | 0 |
| E | 14.20 | 14.03 | 11 | 0 | 89 |
| F | 34.16 | 20.09 | 0 | 0 | 0 |
| G | 30.78 | 27.94 | 88 | 12 | 12 |

## Reconnaissance playtest

Report strength as a 25-point interval rounded upwards, or 10 points for
a sighting adjacent to friendly cavalry or a probing division. Cavalry
adds one hex to its normal sight radius. Freeze both location and strength
on losing sight. Preserve the qualitative band for existing clients.
Record only a 25-point range for the combined strength of opponents that
actually fight at the start of each combat interval. Friendly withdrawals
before combat yield no new estimate. These values are prototype assumptions.

## Command links (prototype)

Use axial distance to the assigned parent HQ, following the hierarchy up to
army level. Scenario defaults are `corps_range` 4, `army_range` 6 and
`command_delay_ticks` 1 per broken link. An unavailable assigned HQ breaks
the link. Units without a parent act independently. Range is inclusive.
A fresh route records its initial delay. Recovery and disengagement precede
transmission, which consumes no travel fatigue. An unchanged order continues
without a new delay. Contact response, Hold and Defend remain local actions.

The baseline plans from its side's observation. HQs consider one adjacent
step toward their subordinates while avoiding known threats. Divisions
garrison occupied objectives, rest when depleted and prefer uncrowded goals.
A stale report at an unseen objective prompts a probe. While there are
unheld objectives, retain one garrison and release spare divisions. Prefer
routes around observed enemies and full friendly stacks. Rank reachable
attack pairs by objective value, approach separation and arrival time.
Attackers below 50 cohesion rest before attempting a fresh assault except
on the final turn. When all objectives are held, reported enemies within
two hexes increase reinforcement priority.

Corps missions produce a one-time draft of ordinary individual orders.
The draft considers only eligible direct subordinates on Hold and reserves
space for friendly occupants and inbound orders. Ranking uses public routes
and friendly command delays. The player chooses which proposals to submit
through the existing atomic order packet. No standing automation is created.

## Operational opponent prototype

Each army remembers its last observed holdings and main objective. Its
preference for the same objective lasts three turns. Losing ground can
redirect the effort for two turns. Depth and interior doctrines hold a
ready division back when at least four formations remain and release it
for relief, exploitation, counterattack or the last two turns. Ready
pairs may spend up to two extra hours seeking a separate approach within
the current turn. These are playtest heuristics. Visibility, movement
costs, order delays and combat rules are shared with human commanders.

If the army still holds a territorial majority, it checks whether losing
a threatened objective would cost that majority. Depth and interior
commanders protect such positions under local pressure. Forward and
offensive commanders require a more exposed flank. Interior reserves
seek a road position that minimises the longest distance to the key
holdings. On the last turn, planned paired attacks allow at least a
fifth of the interval for fighting before scoring.

## Supply prototype

The optional scenario `supply` object contains one or more depot coordinates
per side, keyed by `blue` and `red`, plus a positive `range_ticks`. All
depots are public. Minimum travel cost from any open friendly depot uses
the movement graph, including roads and fords. Enemy infantry and cavalry
interdict their hex and unscreened adjacent hexes. Friendly infantry and
cavalry screen only their own hex. Staff counters neither consume nor block
supply. There is no discrete wagon movement or depot inventory.

After movement and combat each interval, add 8 stock per hour with a
connection or subtract 4 without one, clamped to 0–100. Each missing
point reduces combat power by 0.35% and Hold or Defend recovery by 0.75%
starting next interval. Preparation and order eligibility stay unchanged.
These are experimental values. The true route stays private. The projected
route in a report uses only current sightings. A failed delivery reports
the affected friendly formation and time, with no cause or enemy location.

## Report age

Confidence describes the observation method. It does not rate an
opponent's fighting ability. The simulation clock ages a lost contact
across turn boundaries. Keep the original strength band, identification
and hex until the next observation. A rechecked position or a report
twelve hours old enters the archive. Reacquisition uses the original
contact number. These are prototype conventions shared by both armies.


## Control and routing trial

Initial occupation and subsequent entry by infantry or cavalry set control.
Check after movement and combat, including retreats. Leaving the objective
empty preserves ownership. Contested arrivals without actual entry do not
transfer control. Score each flag once. Store actual control privately and
maintain a separate last observation per army for areas outside sight.

Automatic routes exclude full friendly intermediate stacks where possible.
A single optional `via` hex splits pathfinding into two legs. The browser
submits the previewed path as an explicit route. Forced passages and full
destinations retain the ordinary wait-for-space rule. HQs ignore this cap.

## Relief and simultaneous capacity

After contact and HQ evasion, provisionally admit all ready friendly moves.
Remove excess arrivals, restoring their places at origin, until every hex
fits. Prefer reciprocal movement, then ascending counter ID. This allows a
column to fill a spot vacated in the same interval, including exchanges
between two full stacks. An ordinary move still pays all travel and control
delays. The rotation shortcut issues two ordinary march orders together.
They resolve independently whenever space permits.

## Two-approach planning trial

Search each neighbouring hex for a route that avoids the target until the
last step. Pair routes from distinct divisions whose approach hexes lie two
hexes apart. Prefer the earliest joint arrival, fewer shared hexes, shorter
total travel and higher cohesion relative to fatigue. The estimate includes
known lateral control delays. A flank attack requires both formations to
arrive within the turn. Staging stops on the approaches and leaves attack
orders to the commander. This grants no bonus unless the usual combat
conditions hold when contact actually occurs.

## Garrison decisions with persistent control

A local detachment within two steps can occupy a visibly ungarrisoned
objective. It cannot be engaged, still recovering from retreat or guarding
another objective. When holding under half the territorial points, an
unthreatened single garrison can leave during a counterattack or the final
turn. Current and recent contact reports within two hexes prevent release.
The commander uses last observed ownership for unseen positions.

## Scheduled relief trial

An optional scenario `relief` block lists a receiving side, objective hex,
ordered turn numbers and points per check. On the last tick of each listed
turn, after combat and delivery, a living supplied regular formation of
the receiving side must be on the target. A success pays the receiving
side and a miss pays its opponent. Ordinary territorial scoring remains
unchanged. Both sides know the schedule. Only the receiver gets midgame
confirmation. Save the completed checks and reveal them at scenario end.

The receiving commander can redirect forces to a reported break in the
least-cost road to an isolated garrison. It can send a screen into an
unobserved gap. It has no access to hidden positions or the true line.
These checks are abstractions for prototype play, without physical wagons.

## Dated operations and arrivals

A scenario can give a local ISO date and time in `start`. Dated turns
last 12 hours in half-hour intervals. Day begins at 06:00 and night at
18:00. An interval of night marching earns half a normal interval of
progress and costs normal fatigue. Fractional progress survives dawn.
Travel previews include changes of light. A night's sight radius is one
hex shorter with a one-hex minimum. Close contact and supply tracing use
the same rules at all hours. These are prototype assumptions.

A unit with `arrival_turn` waits off map until that planning boundary.
Check entries in scheduled order and break ties by ID. A blocked road,
including a contested hex, delays entry until the next planning boundary.
Only the receiving commander sees the schedule and notices. Entering
formations receive fresh orders normally. Waiting units have no influence
on control, visibility, supply or combat. Undated scenarios retain the
existing movement and sight rules.

## Escape and containment

Optional exit roads turn survival into an operational choice. A formation
can stay to guard a route or give up its future contribution permanently
to save its remaining strength. A regular march to the edge never removes
a counter. A side must explicitly order an exit. Interception on the same
interval takes priority. Exits use regular movement and stacking. A
scenario may specify a passage time. One column per road works through
this time after arrival. An engaged unit pauses passage and changing
orders cancels work. Instant exits also take one free interval after
transmission if the unit started on the gate. Only
friendly departures are reported. The points pool is a prototype measure
of how much of the original combat strength could escape.

## Work at river crossings

Scenarios can designate specific ford hexes as bridges. An unengaged
infantry division next to the span can damage it or restore it from its
bank. Demolition only succeeds with the span clear. Combat on the bank
interrupts work. A damaged bridge blocks movement and supply. Infantry and
cavalry ordered across will repair it automatically. A staff alone must
wait. One party works per interval. Work takes normal movement fatigue
and slows at night. The time costs in Ulm are estimates.

A commander sees the last condition observed. Automatic routes and
attack timing use that report, even when out of date. Actual progress
and stock deliveries use the real condition. An unexpected resupply can
therefore be a clue to events across the river.

## Mounted columns

Ulm gives cavalry an advantage on roads. At four kilometres per hex the
prototype averages 4 km/h by day for horse and about 2.7 for foot. Entering
a crossing costs the same for both. Horse can race for a junction but still
has to scout an approach, wait for bridge work and maintain its supply
connection. The three fictional maps retain their existing rates.

## Operation endings

At a turn boundary in an early-ending scenario, an army without living
combat troops on the map or in the arrival queue can no longer contest
the operation. Award points on the position as it stands. Never transfer
a flag because an army leaves the map. In a breakout with no other
scheduled awards, compare secured points against the opposing ceiling.
Count all flags as swingable. Protect only preservation already off map.
Assume all other surviving or expected strength could escape. Stop only
for a strict lead over that ceiling. Concession explicitly overrides VP.

## Breakdown and rally

In scenarios with rally enabled, a forced retreat moves attackers as well
as defenders. A division must take a legal retreat away from the fight or
risk surrender. Forced retreat disorders a formation. Severe failure or
a second defeat before rallying causes rout. Routed troops fall back one
more hex after 90 minutes unless covered. Repeated defeat, morale under
20 during rout or cavalry pursuit can shatter them. Disorder, rout and
shattering multiply combat power by 0.75, 0.4 and 0.2 respectively. Routed
or shattered troops cannot contest renewed contact without cover. They
continue to occupy space until taken, rallied or withdrawn.

An unengaged organised division with 40 cohesion screens within one hex.
A fresh mounted reserve ordered to pursue beside the original position
can react once to an uncovered retreat onto a plain or hill. It spends
12 fatigue, disorganises the retreat and costs the victim 15% of its
remaining strength and 10 morale. The mounted counter represents the
parent formation and stays in place. A previously broken victim can
surrender. The values are prototype abstractions.

Hold until cooldown expires and morale and cohesion both reach 35.
Organised friends or HQs within one hex increase recovery. Shattered
troops require this support. Repeated defeat while continuously cut off,
or pressure on isolated shattered troops, can force surrender. The
previous cut-off defeat ceases to count on resupply.

## Movement scale trial

The two Ulm operations use one speed table. At 4 km the baseline reproduces
the original terrain costs. At 6 km the same physical route takes the same
time within the resolution interval. Crossing, fatigue, forced speed and
cohesion costs scale with distance. Queuing and bridge construction remain
elapsed work. Command radii, visibility and stacking still use map units.

## Limited transport trial

Keep connectivity distinct from replenishment. A usable line allows
communication and train dispatch. Actual supply stock drives combat power
and recovery. Dispatch capacity represents available transport making
round trips. Rationing follows formation size, arm, current activity and
distance. Historical mission points do not enter allocation. These prices
and capacities test decisions about concentration and endurance. No
historical daily ration or wagon count is implied.

### Two-road check

In a synthetic junction test, two infantry divisions march 24 km from one
depot, either over a single crossing or down separate roads with a crossing
each. The second column arrives 2½ hours later on a shared road. Then,
with both divisions at full stock, simulate twelve hours of battle demand
without casualties. They retain 52 each through one crossing and 100 each
through separate crossings. That gain comes at the cost of fighting in
separate places. Both map scales give the same stock result. At 4 km per
hex the lead arrives in 9½ hours, at 6 km in 10 hours. The crossing occupies
a whole hex at each scale and arrival rounds up to a half hour.

### Garrison stores and lines of retreat

A defended objective may hold a finite local reserve. In The Turning
Movement the provisional 360 loads at Ulm would sustain two full infantry
divisions for 20 hours of continuous battle with no incoming deliveries.
This is a playtest assumption. Train deadlines still require an open line.
A local reserve does not clear isolation or prevent surrender.

For automatic retreats under the rally rules, check legal steps and
exposure to adjacent enemies first. Avoid enemy-held flags and favour
a route to friendly depots clear of the position being lost and ongoing
fights. Use distance along the supply tree to break ties after exposure.
An explicit withdrawal can still take the first legal step of its order.

### Active crossing defence

The v4 trial gives prepared bank infantry a limited reaction at an
adjacent vacant ford. A minimum of two quiet hours, 40 cohesion and at
most 75 fatigue are provisional. The guard stays on its bank. It contests
passage through ordinary combat without gaining terrain or preparation
benefits away from home. A direct attack on its own hex takes priority.
An occupied crossing must be defended by its occupants. This preserves
a choice between guarding a town, occupying a crossing and pinning the
bank guard before the columns attempt passage.

### Standing reserve orders

A commander can commit a formation in advance to reinforce one post.
The wider observation trigger trades earlier movement for exposure to
feints. Either trigger requires an actual report. No reserve observes
through fog or reads enemy orders. A pinned reserve cannot respond.
Alert troops recover fatigue at the Defend rate, without preparation
or cohesion recovery. Mobilisation takes one half-hour in the v5 trial.
Ordinary command, route, supply, contact and stacking rules still apply.
A response is a one-way march followed by Defend. Redeployment requires
a fresh decision.

### Attacking a river line

The opponent can choose a passage when reported resistance covers a
river with several crossings between the same banks. A column should
keep moving through an open crossing, concentrate on a defended one and
reconsider after two turns without progress. A spare infantry formation
may probe a second post. Different commanders accept different levels
of exposure to reported opposition. The planner never sees through fog.

An approaching departure can be more urgent than turning a flank. The
army opposing a moving schedule first considers a mounted raid, a pair
within reach of the next departure and, for direct commanders with
enough troops, a position along the likely supply approach. The estimates
are provisional and use public geography. A different route or an escort
can defeat the attempt. No extra movement or combat bonuses apply.

### Defending successive stations

The receiving army has to choose between combat power now and security
later. It can reinforce a station facing repeated departures, cover each
later site and back up the next garrison. A nearby support formation can
watch for an approach if the station is occupied and the rules allow
standing reserves. A reported enemy at the site calls for an attack.
A commander favouring depth can dispatch cavalry early and commit a
second formation to the rear. The time required to move between sites
makes this a gamble. These priorities are experimental AI behaviour.

### Movable field depots

One finite reserve per army tests the decision to stage early, keep the
reserve safe or shift it to another axis. Until the first dispatch it
is held off map and can enter at a permanent friendly supply source.
The selected position takes handling time, transit and setup. Packed
wagons carry the remaining reserve, never a fresh allocation. A convoy
in transit may change its destination or unload where it has stopped.
Abandoning an exposed stock risks permanent loss on enemy entry.

An open field depot covers current consumption after permanent dispatch
and fixed stores. Its short local routes use residual transport and actual
interdiction. It grants no sight, control, passage, escort, resupply bonus
or mission credit. Both commanders can see enemy wagons or a depot within
normal sight. Only the owner sees the load balance and orders. The v6 rates are provisional
and the reserve is an abstraction of committed transport and goods.

### Traffic and freight

A column's passage leaves less road space available to the next column
and to routine deliveries. Friendly entrants from separate roads converge
on a single bridge queue. A successful move takes priority over wagons
finishing a step at the same time. Unsuccessful entries reserve no road.
Preserve reciprocal movement on ordinary roads, exemptions for HQs and
the final deployment of attacks and probes. The model abstracts a moving
column by its tail at each entered hex. These playtest assumptions do not
model a continuous physical column or a historical wagon count.

### Field supply decisions

A commander can ask the staff where the projected line would struggle
in a simultaneous battle. Keep this estimate conditional. It should
help choose an axis, leaving the player to weigh actual contact, timing
and the danger of losing the reserve. The staff cannot know where an
unseen opponent will move. The local opponent uses the same estimate,
may decline to move a working depot and can act on a sighted opportunity
to overrun enemy stores. Neither commander gains sight from the train.
These decision thresholds are prototype choices.

### Changing a march

Under v8 a column continues spending effort and drawing supplies on
the old route while a delayed change travels. The new order starts
after the delivery interval. Redirecting a column can therefore cost
a return march. The longer delay in the dusk test is a deliberate
stress case. This first version abstracts the courier's journey as
time per broken link. Standing orders, local posture changes and
contact response keep the existing rules.

### Scouts, screens and report age

Under v9, a division can act on a local encounter before army headquarters
learns about a sighting. Freeze the estimate when observed. Prefer a fast
observer and distinguish time seen from time received. A combat report
has priority. Initial intelligence is available at deployment. A cavalry
screen denies a view from a particular bearing, so an observer to the
flank can still pick up the column. Using any shortest hex line for
screening and the same link penalty in both directions are prototype
assumptions. Only enemy counter reports use this additional delay.
