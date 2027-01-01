# Schwerpunkt

See the [development roadmap](ROADMAP.md) for the shared engine, period profiles and release criteria.

An original operational hex-and-counter wargame with two experimental Ulm
operations and three fictional scenarios. Both sides plan in secret, then
watch twelve hours of movement and combat unfold. The Napoleonic-era
rules and balance are experimental.

## Run locally

Requires Python 3.10+ and a modern browser. No third-party dependencies, Node
installation, subscription, or API key.

From the project directory, run

```sh
python3 run.py
```

A browser should open at http://127.0.0.1:8765. If not, open the address
manually. Use `python3 run.py --no-browser --port 8766` if you prefer another
port. Stop the server with Ctrl+C. Save before stopping it.

Click **New game** to browse scenarios, read either army's briefing and
choose a command. **Start game** replaces the current game. Save first.
To restore a save from another map, start that scenario and use **Load**.
Command-line seed and doctrine settings carry over when switching maps.

## Ulm · The Turning Movement

**5–11 October** · Open **New game → Ulm · The Turning Movement**, or run
`python3 run.py --scenario scenarios/danube.json --seed 1805`.
This independent 13-turn opening covers the approach to five Danube
crossings. Both armies stay in play. The eastern part of the map lets the
French pursue a withdrawal toward Augsburg and Munich. Select a depot
in Objectives to locate it.

| Austria needs a supplied combat formation at | Dusk checks | Turns |
| --- | --- | --- |
| Ulm (3,9) | 6 and 7 October | 3, 5 |
| Augsburg (14,13) | 8 and 9 October | 7, 9 |
| Munich (21,16) | 10 and 11 October | 11, 13 |

Ulm begins with **360 local loads** for Austria in new games of The
Turning Movement. Select a division there to see the shared balance.
These stores cover shortfalls in current consumption at the town only.
They cannot send trains, supply the neighbouring bridge or replenish
carried stocks. French capture destroys the balance. Older saves keep
their original supply arrangements.

When forced back, formations using the rally rules favour unexposed
ground and a route back to friendly depots that avoids the lost position.
A damaged or full bridge can still trap the garrison. A manual withdrawal
from contact follows your ordered first step when legal.

Each check awards 10 VP to Austria for a train sent, or 10 to France
if missed. The six flags are worth 46 VP at the end. Preservation
is worth up to 30 per army. There are no off-map exits. Corps have
a three-hex reach, armies five. Each broken HQ link costs 90 minutes
on new movement orders. See [the opening guide](DANUBE.md) for a
paired playtest, assumptions and sources.

An army facing a defended river can now choose another crossing, send
a pair through and probe a second post. If the advance stalls for two
turns the commander reassesses the route. Expect the French to threaten
later stations while another group contests the next departure. Covering
Neuburg with Ferdinand remains useful even if Donauwörth is quiet.
Austria can post a second division at the active station, send troops
ahead and leave a reserve under orders to cover the next station. A
commander favouring defence in depth may commit cavalry early to guard
the rear. Concentrating on Augsburg can then be more effective than
raiding Munich. See [the trials](DANUBE-TRIALS.md) for the matchups.

## Ulm · October 1805

Select **New game → Ulm · October 1805** or run
`python3 run.py --scenario scenarios/ulm.json`. Play 11–16 October in
up to eleven turns, ending by dusk. See [the operation guide](ULM.md) for the
historical sources, design estimates and a first plan for either army.

- **Army of Germany** — Get the army out via Geislingen and Heidenheim.
  Use **Plot exit** under Objectives. Each road passes one division at a
  time, taking eight hours after arrival. Sending a rear guard to hold
  Ulm can buy time and lower the strength needed for victory.
- **Grande Armée** — Decide which road Dupont can cover alone. Bring
  support across the Danube before the escape columns get clear. Holding
  all four towns is worth 32 VP. The two armies split another 100 VP
  based on Austrian strength saved. Preservation is worth up to 30 each.

### Getting the wagons out

At the end of turns **1, 2 and 3**, Austria can send a wagon train out
of Ulm. Each is worth **13 VP** to Austria if a combat formation capable of
holding ground is in town with an open supply line at that instant. Otherwise
France gets the 13. Check **Supply** and the ledger above Objectives.
Carried stock alone cannot move the train. A flag stays yours after
departure, but an empty town cannot dispatch wagons. France learns the
actual receipts only at the end. Older saves retain their previous scoring.

Suchet now enters from the south on turn three. Oudinot starts on the
Krumbach road. The opening gives the French a choice between a rapid
assault, interception and a wider screen. The timing and train values
are experimental. They do not assert a historical wagon timetable.

### Ending the operation

Ulm checks for an early result at each turn boundary. It stops when one
army has no combat troops left or expected, or when even the best remaining
result for the trailing side cannot change the winner. The check gives the
trailing army every flag, every outstanding train and the benefit of all possible escapes or blocks.
A possible draw keeps play open. Actual scores use the flags captured and
troops saved when play stops. The last replay stays available.

In any scenario choose **Concede…** during planning to give the other army
the win immediately. Confirm the army in the dialog. Reopen committed orders
first. No further combat or supply checks take place. The score is a record
of the position when conceded. In the file workflow the equivalent command
is `python3 -m wargame.headless concede private-save.json red`.

### Keeping a reserve

In Ulm a forced retreat leaves a division **disordered**. It can Hold or
Withdraw. **Routed** troops fall back again after three intervals unless
covered. **Shattered** troops need an organised neighbour or HQ within one
hex to rally. Routed and shattered formations can only Hold. They cannot
capture ground or cut a supply line. Recovery requires at least 35 cohesion
and morale after the cooldown. Hold is faster near support.

Keep a free division with at least 40 cohesion within one hex of a retreat
to screen it. A second forced defeat while continuously cut off can mean
surrender without cover. Restoring the supply line clears this risk. A
formation caught while routed or shattered can also surrender.

Select free cavalry adjacent to an enemy and click **Reserve for pursuit**.
If the enemy breaks onto unscreened plains or hills, the horse pursue
once, inflict straggling losses and return to Hold. The cavalry must have
at least 50 cohesion, at most 60 fatigue and no cooldown. The equivalent
order is `{"unit_id":"F-Kle","type":"pursue"}`. Sightings may report
retreating troops. Only their commander gets the exact condition.

### Columns and mounted movement

In Ulm two friendly divisions taking the same road in the same direction
must pass each edge at least 2½ hours apart, even across turns. The longest
wait gets priority, then formation ID. The route dialog warns about shared
stretches. Arrival estimates assume a clear road. Shift-click a waypoint to
use another approach, or send the leading division ahead on its own.
The final step of Attack and Probe represents troops deploying together.
It is exempt, as are HQs, opposite traffic and cross-country movement.
In v7 all approaches onto one crossing use the same queue, even from
different banks. The spacing is a prototype assumption.

Wagons use the same queue as marching divisions. On a simultaneous
arrival the troops enter first. For 2½ hours after passage the road
has less capacity for deliveries. A marching division takes 50% and
a field convoy 25%. The same reduction applies to the entrance to
a crossing. Existing local limits still matter and the dispatcher
can try a second road. Turn on **Supply** and hover over a segment
with amber bars to check the remaining time. Review earlier traffic
in replay. A clear-road estimate cannot predict a newly formed queue.

In the two Ulm operations, compare the **distance** of a march. Fresh
foot troops need 22½ minutes per road kilometre by day and mounted troops
need 15. At night both times double. The table shows ordinary daylight
travel before fatigue, repair, traffic and enemy delays.

| Map | Hex | Road infantry | Road cavalry | Road crossing |
| --- | ---: | ---: | ---: | ---: |
| Ulm | 4 km | 90 min | 60 min | 120 min |
| Turning Movement | 6 km | 135 min | 90 min | 180 min |

Arrival is reported at the next half-hour. Time left over carries along
the plotted route, so 12 km on the road takes infantry 4½ hours on either
map. Scale also affects off-road movement and cohesion lost per step.
These rates are experimental. The earlier trial tables used fixed hex
times and remain as historical comparison data.

A single diagonal marks cavalry and a cross marks infantry.
Select a formation for its movement details. At full-map zoom, exits
and objectives have priority over small place names. Hover a hex for
its name or zoom in for counter identifiers.

### Spending strength on speed

Choose **March pace** in the Ulm order dialog. Compare both timetables
before picking a stance. A forced march saves 7½ minutes per
overland kilometre by day, down to a minimum of 15 minutes. It cannot hasten a crossing,
bridge work or exit passage. Riding along a good road already hits
the minimum. The preview shows both fatigue and straggling estimates
before you choose. It explains when speed limits or crossing work
prevent any gain. These costs are measured on arrival. Troops reaching
their destination early can recover before the end of the turn.

For a quick check in **The Turning Movement**, select Ferdinand and
Klenau together and plot an attack on **Donauwörth bridge (17,7)**.
The town at **17,6** awards the points. At ordinary pace, the clear
route takes Ferdinand 7½ hours and Klenau 19½ hours. To hurry only the
infantry, give separate orders. See [the bridge test](DANUBE.md#the-donauwörth-bridge).

- At 60 fatigue add 7½ daylight minutes per km to the next step. At 85 add another.
  Step costs are fixed on departure. At night that penalty doubles.
- Ordinary movement adds two fatigue per hour. From 60 fatigue, 1% of
  surviving strength falls behind per hour of marching. Forcing costs
  four fatigue and 1% straggling per hour from the start. The cap is 25%.
- Stragglers reduce combat power. **Hold** with a live supply link
  brings back two percentage points per hour. Anyone still behind at
  exit is lost to the operation, reducing both breakout and preservation.
  Queues, enemy control and fighting may change the forecast.

### Field depots

New games on both Ulm maps give each army one reserve of **120 loads**.
Earlier saves keep their original rules. Select **Field depot** on the map
toolbar. Click a hex for an estimate. Shift-click a waypoint first to
go around a threatened road. When available, the base selector can
override the fastest reported route. The dashed line shows the planned
march. Shading shows the ground the depot could serve given current
reports. The numbers count formations there now. Check the opening
turn, then choose **Send wagons**. This leaves formation orders alone.

Try **Suggest site** after plotting your divisions. The quartermaster
checks where supplies would run short if the projected line fought
simultaneously. The suggested loads per hour are potential issues under
that assumption. A march can use considerably less. Check the road and
your screen before sending. The suggestion is a draft and you can click
another hex. When a convoy stalls, the same button can suggest a detour
around a reported obstruction. A pending order stays yours to revise.

The local opponent uses the same reports and may divert a spare nearby
formation to seize a visible, unguarded depot. A screen can keep wagons
moving, but they have no defence of their own. In a breakout the adviser
avoids the exit hex itself and discounts troops due to leave this turn.

**Cancel change** removes a pending instruction before resolution. Close
or Escape dismisses a preview. **Locate** centres the wagons. After
departure use **Relocate** to replot. Replotting loses partial progress
on the current step. Choose the current hex in transit to unload there.
The supply overlay shows permanent sources as **D**, wagons as **W**
and open field depots as **F**. You can inspect the same information
at each replay interval. A sighting of enemy wagons gives their position
alone. Their orders and remaining loads stay private.

Choose a position behind the troops before the road becomes dangerous.
Wagons spend 90 daylight minutes packing, move at ordinary foot speed
and spend another 90 minutes unloading. All three take twice as long
at night. A depot can open on passable land outside a crossing.

A broken bridge or unscreened threat ahead stops a convoy on its
plotted road. Restore the route or replot to go around the obstruction.
A cut behind the wagons leaves the cargo intact. Enemy combat troops
entering the site destroy the remaining stock. Guard it with a division
if you intend to stay. The wagons provide no reconnaissance or protection.

An open depot covers current shortfalls within 18 road-equivalent km
at up to 12 dispatch loads per hour. Distance and space on the local
roads matter. It cannot refill carried stores, restore communications
or send a victory train. Once you spend a load it is gone. Moving the
depot again takes it out of service until it reopens.

Run `python3 -m wargame.headless depot-advice private-save.json blue`
to print a suggestion or `null` without editing the save. The file
commands `baseline` and `simulate` can now send wagons themselves.
For a headless order add `"depot":{"type":"stage","target":[14,13]}`
to a current order packet for the Danube opening. Use an empty `orders`
list to leave every formation alone. Optional `source` chooses a friendly
base before departure and `via` specifies a waypoint. Omission preserves
orders. A null `depot` cancels a pending change. See the [transport
trials](TRANSPORT-TRIALS.md) for direct supply and staging comparisons.

### Danube bridges

Check **Bridges** in Objectives for the last report on each span. Select
a single infantry division on either bank for **Demolish** or **Repair**.
Both orders leave it on its bank. Demolition takes two daylight hours and
blocks supply. Troops occupying the bridge stop the demolition. Contact
on the bank pauses the work.

An infantry or cavalry column ordered across a damaged bridge will repair
it before crossing. HQs need a combat formation to do this. Repairs need
five daylight hours. Work runs at half pace at night. Several divisions
cannot speed up a single repair. A black pair of lines marks a bridge, a
red cross marks reported damage and dashed lines mean it is out of sight.
Route estimates include **reported** damage, which can be out of date.

In the order file, use `{"unit_id":"A-Gyu","type":"demolish","target":[10,10]}`
to damage Elchingen from its north bank. Use `repair` to reopen it without
advancing. The crossing reports are in `crossings`. Browser saves made
before bridge work was added start with the crossings open.

## Dated operations

Check the turn header for local time. Day lasts from 06:00 to 18:00.
At night, troops march at half pace and sight is one hex shorter (minimum
one). An ordinary march still costs two fatigue per hour. Order previews account
for dawn and dusk. Attack times remain relative to the start of the turn.

Open **Reinforcements** above the roster to see friendly arrivals and
select an entry road. Troops arrive ready for orders at the beginning of
their scheduled turn. A full, enemy-held or contested entry can delay
them until the next turn. The three undated maps keep their original rules.

## Leaving the map

On a breakout map, select one or more combat formations out of contact.
Use **Plot exit** under Objectives or right-click an **EXIT** road and
choose **Exit map**, then choose a stance. This order is permanent once
the formation gets through. Use **March** to keep troops on the road.
**Withdraw** remains a way to break contact on the map.

Only the surviving strength that escapes counts towards the breakout
pool. The containing army scores the remainder. Expand **Saved** for
your departures. The opposing player sees their share at the final score.
A departing formation retains its preservation value and leaves any
captured flag in place, but provides no sight or supply screen.

## The Relief of Veyr

`python3 run.py --scenario scenarios/veyr.json` starts a six-turn relief
operation on the lake roads. As the Relief Army you hold Veyr (12,6)
with two isolated formations. The Army of the Lakes controls Old Causeway,
Abbey Hill and South Quay. Try a direct breakthrough or send a column
around a lake to screen the road behind the defenders.

At the end of **turns 2, 4 and 6**, the West earns 10 VP if at least one
of its infantry or cavalry units is in Veyr and receiving supplies. Otherwise
the East earns those points. A flag alone cannot receive supplies. These
points are banked separately from final control and preservation. The
western player sees each delivery result in the objectives panel and journal.
The East sees the schedule and learns the results when the game ends.

The supply trains are abstract. Toggle **Supply** to inspect links.
Seizing the causeway alone may leave the road cut by a nearby enemy.
A friendly division can screen its own hex. The garrison can fight on
carried stocks even while it misses a delivery.

## The Long Hook

Launch the second fictional scenario from the project directory.

```sh
python3 run.py --scenario scenarios/long-hook.json
```

The Grey Guard must keep the east road open for three days. The Army of
the West has six infantry divisions and light horse against four infantry
divisions and guard cavalry. The defenders begin on all three objectives.
Switch viewpoints before issuing orders to command the Guard.

| Objective | Hex | VP |
|---|---|---:|
| Tollhouse | 6,7 | 14 |
| Linden | 10,7 | 24 |
| East Gate | 14,7 | 32 |

The western main body can reach the Tollhouse in three hours. Its detached
Flying Column can turn south at Old Ferry or stay on the north road for
Reed Ford and the gate. The Guard can reinforce the ridge, prepare Linden,
or send its grenadiers east. Both armies have cavalry for scouting.

Infantry and cavalry capture an objective when they enter it, even if
they march on. It stays yours until an enemy combat formation enters.
HQs cannot capture. Winning a fight still requires an advance onto the
hex to take control. The Guard starts with all three objectives. At the
end of turn six, each objective scores once for its owner. Force preservation
adds up to 30 points. A force holding the Tollhouse and Linden leads the gate
holder by just six territorial points. Launch the same scenario to reload a
save. The default Crossroads game lasts ten turns.

The objective list distinguishes ungarrisoned holdings from neutral ground.
Outside sight, the last reported owner can be out of date. Older saves
initialise control from current occupants since previous captures were
never recorded.

## Turn replay

When a turn resolves, playback starts automatically at 4× speed. Friendly
counters move between recorded positions. Pause to inspect an interval or use
**Skip** or Escape to go straight to the new situation. At the end, the
game returns to live play automatically.

Select **Replay** above the map to review the turn again. The first frame shows
the opening positions. Play, step, or drag the timeline to any interval.
**Next contact** pauses at the next reported sighting, combat event or
change of enemy strength band. The map centres on the report. Read the
interval's estimates in the right panel or toggle Chronology in the battle
viewer after playback.
Lines mark friendly movement since the previous frame, and red hex outlines
mark combat. Select a counter to inspect its order, movement progress and
condition. The report panel shows events for that interval. Escape or
**Exit replay** returns to the current game. A private save includes the
latest resolved turn for both sides. Older saves start recording at the next
resolution.

Open **Journal** in Battle Record during playback or after the turn.
It lists the latest resolved turn in time order. Filter to combat,
sightings, supply, objective observations, movement or orders. Select a
report to pause at its interval and centre the map on the reported hex.
Highlights include changes in observed control and delivery interruptions.
Dashed movement traces between consecutive enemy sightings appear only
when both positions were observed. Exit replay to restore your live map
position and selection.

## Defence and fatigue

Select one or more divisions and click **Defend here** to prepare the current
hex. Each quiet hour adds 5% defensive power up to 20%. Combat pauses the
work. Planning edits preserve preparation. Resolving a different order or retreating clears it. The JSON order is
`{"unit_id":"B-D1","type":"defend"}`.

In new Ulm games, infantry defending a bank can **contest a vacant
crossing** after two quiet hours with at least 40 cohesion, no more than
75 fatigue and no cooldown or disorder. Select the infantry to see its
guard status. The outline on adjacent fords is dashed while preparing
and solid when ready. A division can contest one crossing at a time.
The counter stays on its bank and fights without the bank's defensive
bonus. A direct assault pins it there. Defending the span itself gives
the usual preparation and terrain benefits.

Use **Hold here** to rest. Per half-hour outside combat, Hold removes 2 fatigue
and restores cohesion and morale. Defend removes 0.5 fatigue. Active travel
adds 1 fatigue and fighting adds 3. Every 10 fatigue reduces combat power
by 3%. Inspect a counter or open the battle report to see the effects.

## Committing a reserve

In either new Ulm game, select a free combat formation, right-click the post
it should reinforce and choose **Reserve**. Ctrl-click to assign several
formations. Choose a trigger, pace and stance. You can use a waypoint.

* **Contact at post** reacts to friendly combat there, a garrison under
  attack, or an enemy combat formation sighted on the post.
* **Enemy within one hex** also reacts to current enemy sightings around it.
  The highlighted perimeter shows this wider watch. A feint can draw the
  reserve away. Sight of an HQ or fleeing troops cannot trigger a response.

The reserve waits at its original hex and recovers fatigue slowly. It does
not dig in. An alert commits it to a march along your plotted route. Allow
30 minutes to mobilise plus HQ delay at release. The preview assumes an
immediate alert. If your intended post is out of sight consider sending
a screen. The reserve has no special ability to detect the enemy.

A formation in contact must break free before responding. After release
the order persists even if the enemy retires. Arrival switches the unit to
Defend. Replacing the order, including with Hold, cancels the assignment.
Look for release notices among journal highlights.

For example, with Klenau guarding the Donauwörth span, move Ferdinand
to 20,7 to screen the approach to Neuburg. On the next planning boundary
you can issue the following order.

```json
{"unit_id":"A-Fer","type":"reserve","target":[22,6],"watch":"approach"}
```

Omit `watch` for the narrower `contact` trigger. The usual `via`, `path`,
`stance` and `forced` options apply. Attack timing is unavailable.

## Reading enemy strength

**Enemy contacts** in Operations lists each sighting with a contact number,
hex, time and strength range. Select a row to centre the map. Click a reported
counter to inspect that hex, or hover for a quick estimate. Strength is in
game points. A full Crossroads division has 100. A stale range describes
the last sighting, even if the formation has since moved or taken losses.

**Reports in transit.** New Ulm games start with an immediate briefing.
After that, an enemy formation sighted by a distant observer can move
before its report arrives. Check **Enemy contacts** for the age of the
sighting. The fastest observer sends the report, paying the same delay
per broken HQ link as a movement order. Close reconnaissance wins a tie.
The reported range describes what the observer saw at the time. Combat
contact remains immediate. The delay applies to enemy counters. Bridge,
objective and wagon observations still use local sight.

**Cavalry screens.** Place fresh cavalry between an enemy observer and
the formation you want to conceal. Free, orderly cavalry on a shortest
hex line blocks the view of more distant counters along that bearing.
Moving another scout to the flank can reveal the column. An adjacent
observer can always see through to the next hex. Fighting or disordered
cavalry cannot screen. Terrain and darkness still affect observer range.

Close reconnaissance gives **high** confidence and ordinary sightings
give **moderate** confidence. A lost contact shows **low** confidence and
the time since observation. Its dashed counter leaves the map after 12
hours unseen, or sooner if the last position is checked without finding
the contact. The original report stays in **Enemy contacts** under
**Archived**. The local opponent also stops probing archived reports.
Reacquiring the contact or getting a closer look adds a fresh report.

Ordinary sightings use 25-point bands. An adjacent division on Probe or
adjacent cavalry narrows the range to 10 points. Cavalry sees one extra
hex in scenarios that include it. A Probe attempts to disengage after its
own second combat interval, including when it joins an existing engagement.

**View battle report** shows estimated combined enemy strength at the first
and latest recorded combat intervals. Reinforcements and departures affect
these figures. The separate enemy-loss estimate appears when contact ends.
For older saves, the map shows the percentage band recorded at the time
(under 30%, 30–70%, or 70–100% of full strength). Past battles without
recorded estimates are marked unknown. Export intelligence includes these same
side-filtered reports.

## Keeping a line of supply

Turn on **Supply** and select one or more divisions. Each **D** marks a
public depot in army colours. Teal lines show estimated routes from
current sightings. A red ring and **cut** in the roster mean that supplies
stopped arriving. Reports tell you which formation lost its link. A hidden
raider's location stays hidden.

Trace through passable hexes, using roads to extend reach. Enemy infantry
and cavalry block their own hex and all six neighbours. A friendly
formation can keep its own hex open. Staff counters have no such effect.

| Scenario | Blue depots | Red depots | Maximum one-way travel |
| --- | --- | --- | --- |
| Crossroads | 1,7 | 16,7 | 24 hours |
| The Long Hook | 0,7 | 17,7 | 26 hours |
| The Relief of Veyr | 0,6 | 15,3 | 31 hours |
| Ulm · October 1805 | 18,7 and 12,16 | 8,0 and 17,0 | 23 hours |
| The Turning Movement | 9,0 and 19,0 | 24,16 and 18,18 | 61½ hours |

### Limited transport in the Ulm operations

An open route can deliver less than the army consumes. Select a division
to compare its **last interval** with the **estimate here**. The latter
assumes the present order and position, known crossings and current
sightings. Use Supply to locate the estimated bottleneck in amber.
**Short** means a projected loss of stock on a connected route. **Cut**
means no link at the last check. A link is still sufficient for the
scheduled train check. Preserved stocks alone cannot send a train.

Before issuing a movement order, expand **Supply at turn end**. The staff
places your selected moving divisions at their estimated stops and tests
two possibilities, everyone marching or everyone fighting. Compare the
hourly change in carried stock under each pace. Other formations stay
where they are with their current orders. This is a snapshot using present
reports. It cannot predict congestion, future bridge repairs, enemy moves
or how much stock will remain on arrival.

| Activity | Stock points used per hour |
| --- | ---: |
| Rest or wait | 2 |
| Prepare defences or work on a bridge | 4 |
| March | 5 |
| Force a march | 7 |
| Fight | 9 |

Each division carries up to 100 stock points. Deliveries cover current
use first, then replenish up to 6 points per hour. A full infantry
division of strength 100 uses one transport unit per stock point.
Cavalry needs 50% more transport per point of strength. Each depot
can dispatch 26 transport units per hour. Every 100 km of hauling
adds another base load to the depot's requirement. Each road segment
can pass 18, an off-road segment 7 and a crossing 10 per hour.

For example, three full infantry divisions marching across one bridge
need 15 per hour. If it is the only link and the rest of the route is
clear, each receives about 3.33 and uses 5. Opening a second crossing
may help. The dispatcher tries alternate routes before rationing.
There is no need to assign individual wagons. These are experimental
transport budgets, independent of the timed wagon objectives.

### Original fictional operations

Stocks start at 100. An isolated formation loses 4 per hour and regains
8 per hour once linked. One 12-hour turn cut off leaves 52 supply,
reducing power by 16.8% and recovery by 36%. At zero these reductions
reach 35% and 75%. You can still issue orders. The local opponent can
send help to a threatened depot or pull depleted mobile troops back.

Older browser saves for either map start with full stocks when loaded.
Standalone headless scenarios and saves without a `supply` block keep
their previous rules.

## Command and headquarters

Toggle **HQ links** to see your chain of command. Solid lines show links
within range. Dashed lines indicate a delay. Select a division to see each
link and the combined cost. Corps HQs reach four hexes and army HQs reach
six. March an HQ forward to support the next turn's orders. Select the HQ
to check how many direct subordinates it reaches.

Each broken link adds 30 minutes to a new movement order in Crossroads.
A division beyond its corps HQ whose corps is also beyond army HQ waits
one hour. The preview and earliest shared attack time include that hour.
The delay is fixed when you issue the order. A continuing march pays once.
Hold, Defend and breaking contact remain immediate. Withdrawal movement
after disengagement still pays transmission and recovery time.

**Orders in transit.** On both new Ulm games, try turning a distant
marching column back while its lead elements are about to enter a hex.
The current route continues during transmission. The preview shows
where the courier should catch up given clear passage. After submission,
the selected formation shows both instructions and the time remaining.
Replay records where the order arrived. The column rejoins the plotted
route at its new location or returns to the original junction to follow
your waypoints. Contact or retreat cancels the replacement.

This applies to delayed changes between March, Attack, Probe and Exit
routes. A second change replaces the message. Hold and Defend still
take effect locally. A standing formation waits for movement orders
as before. These are provisional rules.

**Changing direction in v7** cancels the old march as soon as you
issue its replacement. A distant division waits in place while the
new order travels. Run `python3 -m tests.command_trials` for the
[dusk reversal comparison](ROADMAP.md#milestone-ii--command-and-intelligence).

### Corps planning

Select one friendly corps HQ, then **Plan corps orders**. Choose a scenario
objective and March, Attack or Probe. Review the proposed divisions, uncheck
any you want to keep in reserve, and click **Issue checked orders**. Cancel
discards the proposal. Each accepted order remains editable on its counter.

The planner considers resting divisions on Hold, skipping those in contact,
below 35 cohesion or at 75 fatigue or higher. It fills open division slots
by estimated arrival time. Probe sends one division. Attack proposes a shared
time when both can arrive this turn. Unchecking a formation preserves the
displayed time for the other. You can revise it manually before committing.

**Stage on two approaches** drafts marches to separate hexes next to the
objective. **Flank attack** drafts a simultaneous attack this turn. Both
options search for an angle of at least 120°, avoiding known opponents
and full stacks. Staging can take several turns. Attacks include estimated
delays from current sightings and can still be interrupted.

For a specific pair, Ctrl-click two divisions and right-click any target.
Choose **Plan two approaches** to preview an alternative to the direct
routes. Uncheck an order to remove its route from the map. These drafts
choose their own approaches independently of a manually placed waypoint.
Cancel leaves orders untouched. Approved orders use balanced stance.

## Movement and enemy control

Each passable hex holds two combat formations. HQs use no slots. Hover
over a friendly stack to see its count. The automatic route avoids full
friendly stacks along the way, even if that means leaving a road.
**Shift-click a waypoint**, then **right-click the destination** to choose
an approach for the selected formation or group. Escape clears the waypoint.
The preview uses the plotted path for travel time and attack scheduling.
If no detour exists, a full hex is flagged in the preview. A formation
must wait for space before entering it. Stacks can change during a turn.

**Rotate a division** by selecting it and right-clicking an adjacent friendly
stack. Under **Rotate with a neighbour**, choose a resting or defending
formation. This orders two opposite marches. Each pays normal travel and
command delays and gives up any prepared position. When both hexes are
full the faster unit waits for the slower one. Contact can interrupt
either order. A formation in combat must break contact first.


Moving between two hexes adjacent to the same enemy division costs one
extra half-hour in Crossroads. Withdraw and entry into an enemy-occupied
hex are exempt. HQs can be delayed but exert no control. Previews assume
clear passage. The replay shows delays and missed attack times.

## Play

- Click a friendly counter or select it from the Order of Battle. Ctrl-click
  additional counters or roster entries to group them. Click normally to
  return to one formation. Use the roster to pick specific units in a stack.
- Right-click the common destination, choose Attack, then select a time
  measured from turn start. The default for a group is the earliest feasible
  shared arrival when available. **As ready** lets each unit attack independently.
  Click a stance to issue the group order. HQs cannot attack.
- Hover over a formation metric to see the relevant combat rule. Cohesion
  affects power, and falling below 25 after losses forces retreat. Stacked
  divisions may coordinate at any cohesion. A selected HQ blocks Attack,
  and an engaged formation blocks scheduling. Check the help bar below the map.
- **View battle report** opens the engagement picker. Toggle formation changes,
  power modifiers and the chronology independently. Reports use the retained
  combat log. Older saves have plain log entries for earlier engagements.
- Choose March, Attack, Probe, Hold, Defend or Withdraw and a stance. Plot a destination
  by clicking a reachable map hex, or right-click it directly. Review the route
  and turn-end estimate, then click a stance to issue the order. Escape cancels
  the preview. Travel estimates assume no interference or congestion.
- Select a location in **Battle record** to see friendly losses and contact
  events in chronological order. Choose **All reports** for the general log.
- Hold cancels movement. An explicit path can instead be provided in an imported order file.
- Drag to pan, scroll to zoom, Fit to reset. The fog toggle only changes shading;
  it never reveals hidden units. Click a stacked friendly hex repeatedly to
  cycle units. Hover over contact counters for the approximate report.
- Choose **Resolve with local opponent** to commit your plan, let the test
  opponent commit its plan, and resolve a turn. The opponent moves HQs toward subordinates,
  usually keeps a garrison at captured objectives and sends spare divisions
  forward. When behind on territory it can release an unthreatened garrison
  for a counterattack or a final push. A nearby detachment can retake a
  visibly empty objective even while the main body defends.
  It tries to bypass full stacks, probes stale reports and pairs ready
  divisions for attacks on reported positions. When it holds every objective,
  it reinforces threatened ground first.
- Or use **Commit orders**, change the viewpoint to the other army, issue its
  orders, and commit those. Resolution occurs once both sides commit. Unfinished
  orders persist, and reports describe the resolution. This is local hotseat,
  not secure network multiplayer.
- Crossroads ends after ten turns. Territorial objective points and force
  preservation determine the test scenario's result.

## Operational opponent

The browser draws a private doctrine per army on a new game. A save keeps
the current objective, reserve, doctrine and recent changes of control.
Capture can release a spare garrison for exploitation. Losing an objective
can draw a counterattack. A separated pair of enemy approaches can bring
the reserve out early. A commander holding a majority of territorial points
can reinforce a threatened key position before retaking a lesser outpost.
The interior-lines reserve looks for a road between the positions it needs
to cover. All decisions use the side's own reports.

| Launch option | Usual priorities |
| --- | --- |
| `--doctrine forward` | Reinforce threatened ground and nearby crossings |
| `--doctrine depth` | Protect valuable rear objectives and keep a reserve |
| `--doctrine interior` | Cover the centre and shift a reserve between threats |
| `--doctrine offensive` | Send ready formations aggressively down a main axis |

For repeatable trials run
`python3 run.py --scenario scenarios/long-hook.json --seed 17 --doctrine depth`.
The seed alone fixes both doctrine draws and combat rolls. Headless
`new` also accepts `--seed`, `--blue-doctrine` and `--red-doctrine`.
Manual orders still work for either army.

## Play against an external LLM without an API key

1. Issue and commit your own orders (Western Army by default).
2. Change the viewpoint to the Eastern Army. Click **Export intelligence**.
3. Provide the downloaded observation JSON to the LLM along with an instruction:
   "You command the side in this observation. Plan this turn using only the
   information provided. Return a single JSON order packet conforming to
   order_schema. Units omitted from the packet retain their current orders.
   No markdown around the JSON. Use valid friendly IDs and map coordinates."
4. Save the response as an orders JSON file, click **Import orders** in the same
   viewpoint, and review imported orders. Commit to resolve both plans.
5. Switch back to your army and repeat.

Example packet (coordinates are fictional game hexes, not geographic coordinates):

```json
{
  "version": 1,
  "side": "red",
  "turn": 1,
  "orders": [
    {"unit_id":"R-D1","type":"march","target":[12,3],"stance":"balanced"},
    {"unit_id":"R-D2","type":"hold","stance":"cautious"}
  ]
}
```

The engine rejects opposing IDs, duplicate IDs, impossible routes, wrong turns
and unknown orders without partially applying a packet. A route is optional:
provide `"path":[[13,3],[12,3]]` only when every consecutive step is adjacent,
traversable, and ends at the target. An observation exposes friendly units,
public map/rules and known or stale contacts, not opposing orders or exact
opposing strengths. Save files contain the full state; **never hand the opposing
LLM a full save**. Anyone with access to the local server/files can deliberately
inspect other viewpoints; the prototype is not a security boundary.

## File-only mode (optional)

The same engine also runs without a browser or listening socket.

```sh
python3 -m wargame.headless new private-save.json
python3 -m wargame.headless observe private-save.json blue blue-intel.json
python3 -m wargame.headless submit private-save.json blue blue-orders.json
python3 -m wargame.headless commit private-save.json blue
python3 -m wargame.headless baseline private-save.json red
```

The last command submits the baseline opponent's orders and commits them.
If both sides are committed, the turn resolves. To play two external agents,
observe/submit/commit both sides instead. To run a quick baseline-vs-baseline
test: `python3 -m wargame.headless simulate private-save.json --turns 10`.
Use a separate save for browser and file-only sessions.

For Ulm, initialise the file with
`python3 -m wargame.headless new private-save.json --scenario scenarios/ulm.json --seed 1805`.
A valid Austrian order is
`{"unit_id":"A-Ker","type":"exit","target":[17,0],"stance":"balanced"}`.
Leave it out of subsequent packets to keep passage progress. The receiving
commander's observation includes `evacuation` and `arrivals` when applicable.

## Implementation notes

- [Scenario data](scenarios) include the original Crossroads map and [Ulm](scenarios/ulm.json).
- Design: `DESIGN.md`; implementation plan: `IMPLEMENTATION.md`
- Engine: `wargame/engine.py`; localhost adapter: `wargame/server.py`
- Interface: `web/`; tests: `tests/`
- Run tests: `python3 -m unittest discover -s tests -v`

Command ranges, reconnaissance, supply and combat modifiers are playtest values.
Convoy movement, detailed historical calibration, a map editor and linked
campaigns remain future work.

For a browser smoke test, install Firefox if needed and run
`python3 -m tests.browser_smoke`. It starts a temporary localhost game and
an isolated headless profile. It checks supply, group orders, contact
confidence, replay, journal navigation, map restoration, scenario selection,
Ulm exits, night turns, reinforcement privacy and save/reload.
Use `--width 1280 --height 800` to check a smaller desktop window.

## Operational trials

Run `python3 -m tests.operational_trials --scenario ulm --openings --first-seed 1805`
for 16 doctrine pairings and 28 scripted games per seed. Add `--seeds 3`
and `--json /tmp/ulm.json` to save every result to a new file. West, east
and split send everyone immediately, with three divisions east in the
split. The scripts leave interrupted routes alone.

| Opening | Garrison at Ulm | Elchingen | Main body |
| --- | --- | --- | --- |
| guard | Leave on T4 | Open | West |
| cut | Leave on T2 | Demolish | West |
| stand | Leave on T4 | Demolish | West |
| split-cut | Leave on T4 | Demolish | Split |

When ordered to demolish, Gyulay attempts to leave west on T2.
Detachments only receive their follow-up exit order if available then.
Compare **guard** and **cut** against `--doctrine forward` and
`--doctrine interior` with the same seed. Watch which road Dupont takes,
which bridge the first reinforcements use, whether the garrison still
has supply at dusk, and how many divisions pass before interception.
Try **stand** to isolate the cost of keeping the garrison another day.

With endurance enabled, a separate check on seeds **2130–2132** gave
the following mean French margins in VP. Positive numbers favour France.
Each cell contains three games. Opponents used ordinary movement.

| Austrian orders | Forward | Depth | Interior | Offensive |
| --- | ---: | ---: | ---: | ---: |
| West | +23.0 | +20.2 | −1.8 | −26.4 |
| Guard | −1.2 | −41.1 | +15.2 | −6.4 |
| Cut | +45.1 | −7.0 | −7.0 | −40.0 |
| Stand | +50.4 | −29.4 | −1.6 | −40.0 |
| Split-cut | +54.6 | +1.7 | +33.2 | −86.0 |

Guard and cut changed rank against different opponents. The immediate
east and split rushes still lost all 12 games each. France won 33 of
48 unrestricted pairings. Of all 132 games, 67 ended before turn 11.
A human can adjust orders or force a march. The small samples test
specific decisions and leave overall balance open.

Run `python3 -m tests.operational_trials --scenario veyr --openings --seeds 2`
to compare a centre push with and without a sally. Four mobile formations
attack through Old Causeway, one stays back. The fortress reserve either
defends or attacks towards 8,6. Both openings keep those orders through
turn two. A third opening sends the Army of the Lakes' flank guards to
the causeway while its siege divisions attack Veyr.

With seeds 1 and 2 across the four opposing doctrines, the first supply
delivery arrived in 4 of 8 centre pushes and 6 of 8 with the sally. These
are small matched trials. The second delivery succeeded in just 1 and 4
respectively, so an early opening can be temporary.

Run `python3 -m tests.operational_trials --seeds 2` for the original 112 games.
Use `--first-seed 3` to check a fresh block of seeds.
Add `--scenario long-hook` to narrow the trial, or `--json /tmp/trials.json`
to write per-game records to a new file. Each seed plays all 16 doctrine
pairings on each of three maps. Two scripted openings add eight Long Hook games.

- **dig** has the Guard defend in place for turn one. Interior lines then
  takes over against each western doctrine.
- **hook** pins the Tollhouse, sends two divisions down the southern road
  and a probe through Old Ferry, and turns Reed Ford with cavalry and
  infantry. The orders persist through turn two. Offensive takes over
  on turn three against each Guard doctrine.

These are approximations of human openings. The script reports western
wins, losses, draws and mean score margin. A recapture means regaining
an objective held at an earlier turn boundary. Isolation counts one hour
per formation cut off for one hour. The JSON also includes control by turn
and turns with an attack order against the counterattack objective. These
figures use both armies' private state and stay outside player reports.

### Current playtest baseline

The two-seed trial after persistent control and simultaneous relief marches
produced the following results. The western margin includes all score
components. A few large defeats can outweigh several narrow wins.

| Trial | Western wins | Eastern wins | Mean western margin |
| --- | ---: | ---: | ---: |
| Crossroads | 16 | 16 | −0.4 VP |
| The Long Hook | 21 | 11 | −9.3 VP |
| Guard digs in | 4 | 4 | −12.6 VP |
| Western hook | 7 | 1 | +8.5 VP |
| The Relief of Veyr | 20 | 12 | +25.0 VP |

Veyr received 4 of 32 first deliveries, 10 second deliveries and 17 final
deliveries. The first deadline is particularly difficult. The western hook
also remains strong. These are small regression samples with scripted or
automated orders. Human playtesting is especially useful on these openings.

### Earlier playtest baseline, 29 December 2026

These figures predate persistent objective control and route detours.
They describe the earlier end-of-game occupation rule on the original two maps.

The six-seed run at that revision completed 240 games.
Positive margins favour the West. Each side uses the same movement,
combat, intelligence and supply rules.

| Trial | Western wins | Eastern wins | Mean western margin | Recaptures |
| --- | ---: | ---: | ---: | ---: |
| Crossroads, free play | 57 | 39 | +2.6 VP | 191 |
| Long Hook, free play | 72 | 24 | −4.1 VP | 38 |
| Long Hook, Guard digs in | 12 | 12 | −13.9 VP | 7 |
| Long Hook, western hook | 22 | 2 | +8.0 VP | 5 |

The West won frequently but narrowly on The Long Hook. Larger Guard
wins pulled the free-play mean below zero. Twenty of the 22 scripted
western victories were by less than 10 points. Both Guard wins against
the hook came from defence in depth. Six seeds per pairing give a
regression baseline. Human play and scenario balance remain open questions.

For a manual check, play the West twice with `--seed 17`, first against
`--doctrine depth` and then `--doctrine interior`. Repeat the same opening.
At the end of turn two, check the journal for the first supply interruption,
where the Guard reinforced, and whether the southern road stayed open.
At the end of turn six, record who held Linden and the East Gate.

## Crossing balance experiments

Run `python3 -m tests.crossing_balance --seeds 100` from the project root.
The seven runs use matching seeds and balanced stance at the central ford.
A attacks as ready. B schedules both attackers at +04h00. C adds prepared
defence. D adds a flank to C. E uses C with 60 starting fatigue. F and G
repeat C and D against two prepared divisions. Results show both armies'
strength losses, defender departure, attacker occupation and unresolved
contact at the end of turn one. These are developer statistics.

In play, the battle viewer gives a broad enemy-loss estimate after contact
ends. Defences reduce incoming losses. A flank weakens that protection and
can prompt earlier withdrawal. A routed formation needs nine intervals to
resume movement, compared with three after an orderly or forced retreat.

## Rulesets

Both Ulm scenarios share [Napoleonic defaults](rulesets/napoleonic-v9.json).
They cover turn length, endurance, rally, column spacing, cavalry road travel,
command and control. The Turning Movement overrides HQ reach and command delay.
The three fictional operations keep their original parameters as controls.

To build an operation, select a profile with the scenario's `ruleset` field.
Explicit scenario values take precedence. A new period can add a JSON profile
under `rulesets/` and reuse the same order, replay and save formats.
Maps, armies, mission schedules and historical exceptions belong in scenarios.

[Paired playtests](DANUBE-TRIALS.md) preserve the original player plans.
Use `python3 -m tests.danube_strategies /tmp/scaled.jsonl --ruleset napoleonic-v2`
for the scale-only comparison. Use a fresh output path on each run.

For the current transport rules, run
`python3 -m tests.danube_strategies /tmp/transport.jsonl --ruleset napoleonic-v3`.
Use `python3 -m tests.danube_strategies /tmp/transport.jsonl --report` to
review outcomes and exposure to shortages without rerunning the games.

For new maps use `supply.range_km` for maximum road-equivalent distance.
For example, 30 allows 30 km by road, less over rough ground. A crossing
uses the profile's crossing cost. Older maps use `range_ticks` (three
units per road hex). Specify just one range. The Supply overlay reports
the equivalent distance for either format.

With **Supply** enabled, hover over a depot or crossing for rated loads
per hour. A map can specify narrower roads, stronger depots and other
exceptions in `supply.limits`. Hover at either end of a modified segment
to see its rating. Actual deliveries also depend on distance and traffic.
See [authoring local capacity](IMPLEMENTATION.md#local-capacity).

### Choosing a rules edition

| Profile | Behaviour |
| --- | --- |
| [napoleonic-v1](rulesets/napoleonic-v1.json) | Original Ulm defaults and fixed movement costs per hex |
| [napoleonic-v2](rulesets/napoleonic-v2.json) | Adds physical movement rates |
| [napoleonic-v3](rulesets/napoleonic-v3.json) | Adds shared transport and activity-based consumption |
| [napoleonic-v4](rulesets/napoleonic-v4.json) | Adds crossing guards |
| [napoleonic-v5](rulesets/napoleonic-v5.json) | Adds standing reserve orders |
| [napoleonic-v6](rulesets/napoleonic-v6.json) | Adds a movable field depot for each army |
| [napoleonic-v7](rulesets/napoleonic-v7.json) | Shares roads and crossings between divisions, wagons and routine freight |
| [napoleonic-v8](rulesets/napoleonic-v8.json) | Keeps a column marching while a new route travels through the command chain |
| [napoleonic-v9](rulesets/napoleonic-v9.json) | Delays remote sightings and lets cavalry screen other formations |

New games use the edition named by their map. A matching older save
keeps its original edition. Restart the local server after changing
profile files. To play with the latest rules, start a new game.

A profile may inherit another with `extends` or supply its own defaults.
A child replaces a whole table when it specifies one. The scenario has
the final say. See [period data](IMPLEMENTATION.md#period-data) and
[versioned saves](IMPLEMENTATION.md#versioned-saves) for the authoring rules.

The [bridge defence trials](DANUBE-TRIALS.md#austrian-bridge-defence-after-the-introduction-of-local-stores)
compare a garrison in Günzburg with one directly on the crossing.
Run `python3 -m tests.bridge_trials --bypass` for the isolated movement test.
