# Transport trials

## Staging across a river

Run `python3 -m tests.depot_trials` for all 24 cases in CSV form.
The main road runs 24 km from the source to a full infantry division.
In the second geography a minor crossing bypasses the bridge at three
loads per hour. Repeat each case at 4 and 6 km per hex, with and without
a depot one step behind the formation. Order the wagons before any
demolition. Leave the original route in effect even if interrupted.

The first twelve hours use normal resolution. Then charge twelve hours
of continuous battle demand, nine loads per hour, with no casualties or
further manoeuvre. A cut happens either before movement or at the turn
boundary after the wagons have unloaded. Values are identical at both
scales. The columns show final carried stock in percent and field loads
spent in the staged case.

| Road | Cut | Direct | Staged | Issued | Left | Connected |
|---|---|---:|---:|---:|---:|---|
| Single | None | 100 | 100 | 0 | 120 | Yes |
| Single | Before | 0 | 0 | 0 | 120 | No |
| Single | After | 0 | 100 | 108 | 12 | No |
| Bypass | None | 100 | 100 | 0 | 120 | Yes |
| Bypass | Before | 28 | 28 | 0 | 120 | Yes |
| Bypass | After | 28 | 100 | 72 | 48 | Yes |

A cut behind the wagons matters less immediately. The isolated division
has only twelve loads left for the following day. The detour supplies a
third of daily battle demand and preserves four times as much reserve.
An early cut strands the convoy. The bypass still supports ordinary
deliveries and the commander can replot the convoy once the cut is known.

Separate tests cover arrival across nightfall, partial depletion, mixed
arms, movement of remaining stock, capture, allocation over an already
saturated road, observation boundaries and interrupted saves. The numbers
are mechanical checks of prototype rates, without historical calibration.

## Shared roads

Run `python3 -m tests.traffic_trials`. Place an infantry division 24 km
from the source and charge it battle consumption for twelve hours. March
a second division from the source to join it or to the end of the other
arm of the junction. The second destination remains separate and offers
no reinforcement to the first division. The timing comparison holds
movement orders fixed across editions.

| Hex size | Route | Arrival | First division stock v6 | Stock v7 |
|---|---|---:|---:|---:|
| 4 km | Shared | 9½ h | 85.10 | 74.14 |
| 4 km | Separate | 9½ h | 100 | 100 |
| 6 km | Shared | 10 h | 85.51 | 74.23 |
| 6 km | Separate | 10 h | 100 | 100 |

For the campaign check run the following with a different new output path
for each edition. Leave optional field orders off to isolate road use.

```sh
python3 -m tests.danube_strategies /tmp/roads6.jsonl --seeds 2 --ruleset napoleonic-v6
python3 -m tests.danube_strategies /tmp/roads7.jsonl --seeds 2 --ruleset napoleonic-v7
```

Across 40 games per edition, the fraction of living formation-hours
with a link but less incoming stock than current consumption went from
28.84% to 30.10% for France and from 21.94% to 23.93% for Austria.
Stock below half occupied 1.31% and 0.60% respectively under v7. France
won 26 games under v6 and 24 under v7. The two seeds per pairing are
a regression check. The main effect is local to crowded routes.

## Local commanders with and without field orders

Run each command with a new file. Both sides use v7. For each map and
seed, pair four command styles against the next style in rotation. Keep
the same map, styles and seed while switching field orders off or on.
Movement, fighting and decisions can diverge after the first change.

```sh
python3 -m tests.field_trials /tmp/field-orders.jsonl
python3 -m tests.field_trials /tmp/field-check.jsonl --first-seed 1820
python3 -m tests.field_trials --report /tmp/field-check.jsonl
```

Each batch contains 32 games. Pool time across living combat formations
of both armies. Short means incoming supplies fell below consumption,
including formations cut off from permanent supply. Low means carried
stock below 50. Count both after each half-hour. Overruns are out of
16 trains when field orders are enabled. Loads issued and lost are
per army, out of 120 each.

| Seeds | Map | Short, off → on | Low, off → on | Overrun | Issued | Lost |
|---|---|---:|---:|---:|---:|---:|
| 1805–06 | Danube | 24.47% → 21.29% | 2.16% → 2.06% | 2 | 22.16 | 12.85 |
| 1805–06 | Ulm breakout | 30.56% → 28.66% | 15.74% → 14.94% | 8 | 17.64 | 44.12 |
| 1820–21 | Danube | 24.66% → 21.64% | 2.32% → 2.22% | 1 | 20.18 | 7.47 |
| 1820–21 | Ulm breakout | 28.38% → 26.66% | 12.68% → 11.88% | 7 | 21.89 | 40.11 |

The second batch used fresh seeds after the adviser was fixed. Both
show fewer short hours, with a smaller difference in low stock. In
the first batch all eight Austrian trains were overrun in the breakout,
six after issuing supplies. A train cannot follow a division off map.
A battle-demand estimate can send stores to a road held only briefly.
This remains a weakness when the front is moving quickly. These paired
runs test general behaviour on two operations. They establish neither
historical consumption rates nor a winning opening.
