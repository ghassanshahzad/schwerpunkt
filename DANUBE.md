# Ulm · The Turning Movement

5 October 1805 at 06:00 to 11 October at 18:00. Thirteen half-day turns.
This is an independent approach to Ulm. The smaller [October operation](ULM.md)
opens on the last day shown here. Saves do not transfer between maps.

## The decision at the river

**Austria.** The first train leaves from Ulm at dusk on turn 3 if a
supplied, organised combat formation holds the town. Ask what you would
still have at Augsburg if you sent a second division back to save the next
train. Klenau starts there, separated from the main army. A French column
can cut his road even while the Austrian flag still flies in Ulm.
Watch the link to the Inn and Tyrol roads. Stored rations cannot dispatch
a train. Use a mounted screen to find which crossing needs a reserve.

**France.** Dupont and Loison have a short approach to Ulm. Farther east
the columns near Nördlingen can cross at Donauwörth, try Dillingen or
make a wider movement through Neuburg. A concentration at one bridge
can get a division across quickly and leave the next one waiting. A
damaged span also cuts supply. Consider whether the eastern column
should cover the crossing, head for Augsburg or bypass it to intercept
the next withdrawal. The Austrian formation you drove off yesterday
can reappear on the next road.

## Counting points

The ledger in Objectives shows each due turn. Click a depot to find it.
At the end of each of the listed turns, **10 points** go to Austria if
an eligible formation occupies the depot and has a live supply link.
France earns them otherwise. A routed or shattered division cannot
dispatch a train. Austria sees the receipts immediately. France has to
act on sightings until the operation ends. A later recapture changes
flag ownership and can affect the next train. It leaves past receipts intact.

| Location | Turns checked | Flag at the end |
| --- | --- | ---: |
| Ulm | 3 and 5 | 10 |
| Augsburg | 7 and 9 | 10 |
| Munich | 11 and 13 | 10 |
| Günzburg | — | 5 |
| Donauwörth | — | 5 |
| Memmingen | — | 6 |

Each army can earn up to 30 more for preservation. No formation exits.
Play ends earlier if one army has no remaining or expected combat troops,
or on concession. The stricter score test on the smaller map depends on
irreversible off-map escapes.

## A paired playtest

Run `python3 run.py --scenario scenarios/danube.json --seed 1805 --doctrine offensive`.
Start twice as Austria. First, defend Ulm through turn 5. In the second
game, try for the first train alone and move the reserve toward Augsburg
on turn 3. Keep the same bridge orders. Compare which bank the French
cavalry reach first, who still has a supplied reserve at dusk on turn 7
and whether the Munich road stays open on turn 11. Repeat against
`--doctrine depth` if one plan looks obviously better.

## The Donauwörth bridge

Use the same opening with a fresh v5 game. The town (17,6) is the
objective. Holding its bridge (17,7) blocks a crossing even while the
enemy owns the town. Check both hexes in the replay.

1. Keep Loudon and Kerpen at Ulm, Hohenzollern on the Günzburg bridge
   and Gyulay on the Dillingen bridge. Send Gottesheim to Augsburg.
2. Order Ferdinand and Klenau to attack 17,7 **as ready** at ordinary
   pace. In the second game force only Klenau. Leave all other orders
   unchanged. Choosing a common attack time would also delay Ferdinand.
3. Compare the first contact, who occupies the span at dusk and when
   Klenau can start preparing his position. Check straggling as well as
   fatigue. After Klenau digs in, compare leaving Ferdinand in the
   centre with staging him at 20,7 and watching Neuburg (22,6) on
   approach. A reserve still needs a sighting or a friendly report.
4. Against a different French doctrine, decide whether to keep trying
   for the span if both formations get pinned on its approach. Check
   the trains and the route to Augsburg before committing a third unit.

See [matched opening results](DANUBE-TRIALS.md#the-race-for-the-span)
for the scripted versions and limits of the test.

## Historical basis and limits

The starting problem draws on the French turning movement north of the
Danube, the concentration at Donauwörth and the prospect of battle toward
Augsburg or Munich. See the campaign maps and discussion in John J.
McGrath, [*Crossing the Line of Departure*](https://www.armyupress.army.mil/Portals/7/combat-studies-institute/csi-books/mcgrath_crossing.pdf#page=31).
The [short operation's source notes](ULM.md#historical-basis-and-limits)
describe the formation names and the later fighting.

This map compresses the region into 25 by 19 hexes of roughly 6 km.
Roads, bridge sites, starting positions and the selection of formations
are schematic. Both operations now use the same rates per kilometre. The opening
trials below preceded the movement change. The wagon
schedule is a design device for testing when to yield ground. It does
not reproduce a historical timetable. No capitulation, forced withdrawal
or battle is scripted.

## Opening trials

Run `python3 -m tests.operational_trials --scenario danube --openings --first-seed 1805 --seeds 2`.
Each fixed opening faced all four opposing doctrines twice. Garrison
defends in place throughout. The other scripts leave their initial
orders in effect for two turns, then hand over to the local opponent.

| Orders | French wins | Austrian wins | Mean French lead |
| --- | ---: | ---: | ---: |
| Both armies choose | 20 | 12 | 8.2 VP |
| Austria defends in place | 8 | 0 | 58.5 VP |
| Austria gives up Ulm immediately | 7 | 1 | 49.0 VP |
| France masses at Ulm | 7 | 1 | 26.2 VP |
| France turns east | 8 | 0 | 43.3 VP |

The eastern movement merits a specific human countertest. It allowed
both Ulm trains in all eight runs but stopped every subsequent train.
Try posting troops at Donauwörth and moving a reserve toward Augsburg
before chasing the diversion near Ulm. These two seeds expose a likely
French advantage. They cannot establish balance against a human.
