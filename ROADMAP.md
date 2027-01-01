# Schwerpunkt development roadmap

The player commands an army through persistent formation orders. A complete
first release should let an author add an unfamiliar operation with data,
play either side, and explain why credible alternatives succeed or fail.

## Boundaries

* The shared engine owns simultaneous time, geography, routes, order delivery,
  contact, observations, logistics accounting, replay and persistence.
* A versioned ruleset defines the capabilities and physical assumptions of
  an era. The first profile models Napoleonic operations. Earlier or later
  profiles can share mechanisms while changing rates, formations, communications
  and transport. Introduce new mechanisms only when a profile needs behaviour
  that existing parameters cannot express.
* Scenario data owns geography, deployment, objectives, calendar, initial
  stocks and exceptional circumstances. Record departures from profile defaults.
  A historical name or formation ID belongs in content and test scripts.
* Manual orders remain authoritative. Staff assistance and AI must use the same
  validated orders and side-filtered intelligence. Preserve reproducible saves.

## Stages and acceptance tests

1. **Movement and logistics.** Derive travel from physical distances. Limit
   movement and supply at shared roads, crossings and depots. Add activity costs,
   field depots and interdiction. Test equal-distance marches at different scales
   and the costs of concentrating or dispersing an army.
2. **Command and intelligence.** Model orders in transit, continued execution,
   reporting delays, reconnaissance, screens and initiative. Test a change
   of plan with nearby and distant headquarters against the same threat.
3. **Battle and withdrawal.** Test frontage, reserves, combined arms, relief,
   disengagement, pursuit and surrender. Compare covered and exposed retreats.
4. **Operational opponent and objectives.** Generalise concentration, reserves,
   threatened communications and withdrawal. Compose missions from control,
   routes, time, survival and concentration. Test unseen maps without custom AI.
5. **Scenario production.** Provide map and roster tools, validation, source
   notes and batch trials. Build a second historical theatre from data alone.
   Use a contrasting period fixture to expose hidden assumptions.
6. **Release.** Validate old saves, large formations, performance, the manual,
   tutorials and scenario distribution. Ship when an unfamiliar operation passes
   stages 1–5 and both sides work through the browser and headless interface.

Crossroads isolates rules. Long Hook tests manoeuvre, Veyr competing priorities,
and the two Ulm operations breakout and concentration. Keep a fixed baseline
and compare paired orders across seeds. A win rate alone cannot establish
historical plausibility. Avoid changing deployments to compensate for an engine
defect. Defer tactical battles, grand strategy and detailed economic simulation.

## Milestone I · movement and logistics implemented

Implemented and tested across two map scales

* Physical rates, fractional movement, pace and time-of-day estimates.
* Shared freight, distance cost, local infrastructure ratings and route
  alternatives. Projected demand for a selected group uses friendly reports.
* A synthetic two-road test, a second independent rules profile in the test
  suite and [matched trials of two player openings](DANUBE-TRIALS.md).
* A finite field reserve with movement, capture and local distribution.
  [Staging trials](TRANSPORT-TRIALS.md) compare cuts before and after
  transfer on two road networks. Both scales give the same balances.
* Temporary road use by marching divisions and wagons. River entrances
  queue across approaches. Cargo and routine freight share existing limits.

* Optional site advice, detours around reported obstructions, and orders
  for the local opponent to stage and raid. See the [paired campaign
  results](TRANSPORT-TRIALS.md). A retreating army can still leave its
  reserve behind when the front moves. Revisit escort and withdrawal
  decisions during operational AI work.

This completes the first set of acceptance checks. Rates and staff
choices remain provisional. Keep the matched map and route tests when
changing command timing or movement.

## Milestone II · command and intelligence

**Implemented** in v8 and v9. Delayed changes, continued execution,
observer-dependent reports and cavalry screens now have reproducible
fixtures. Initiative still consists of local contact reactions and
existing standing reserves. Next test whether a detached commander
can respond to local sightings under an explicit player instruction
before the report reaches army HQ. Avoid silently changing manual orders.

The [dusk reversal trial](tests/command_trials.py) establishes the v7
baseline. A division has completed two of three units of effort toward
hex 8. An enemy column attacks along the road toward the town at 6.
The division can continue east or turn back to defend the town.
The HQ either followed to 7 or stayed at 0. Each row reports the
first change of hex after dusk, measured in the side's replay.

| Order | HQ | Delay | First change |
|---|---|---:|---|
| Continue | Either | 0 | 60 min to hex 8 |
| Return | Near | 0 | 180 min to hex 6 |
| Return | Far | 30 min | 210 min to hex 6 |
| Return, longer delay fixture | Far | 90 min | 270 min to hex 6 |

In the last case delivery takes longer than completing the next step.
Under v7 the division stops immediately anyway. The v8 profile
lets it reach hex 8 before receipt and recalculate the return route
from the new position. The preview and replay both put the unopposed
return to hex 6 at 450 minutes. The 90-minute delay is a test setting.
The courier tests cover contact, a broken route, a revised destination
and saving partway through delivery. The owner sees receipt in replay.
Own-unit acknowledgements have no additional return delay.

Run `python3 -m tests.dispatch_trials` to compare v7 and v9 with seed
1805 and the same pair of local commanders. Each run reloads every
turn's orders before resolution. Under v9 the Ulm breakout delivered
five route changes. On the Danube twelve arrived and one was interrupted.
Of the current enemy contacts counted across all half-hour frames,
378 of 1,324 at Ulm and 1,671 of 2,757 on the Danube arrived with a
delay. These counts include repeated observations. A single pairing
checks that the mechanisms occur in play. Use additional seeds for
balance judgements.

Command ranges, observation radii and stacking remain in map units.
The engine assumes two armies, infantry and cavalry combat formations,
army and corps HQs and a half-hour campaign clock. Expanding beyond these
assumptions needs further engine work.

## Cross-cutting playtests

The crossing guard and standing reserve trials exercise parts of stages
2 and 3 early. The operational opponent now tests alternate river routes
and pressure on scheduled departures. See [the paired trials](DANUBE-TRIALS.md).
Keep static garrison stores separate from the movable field reserve
when comparing these results.
