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
