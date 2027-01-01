# The Turning Movement · paired playtests across rulesets

Run `python3 -m tests.danube_strategies /tmp/danube.jsonl --ruleset napoleonic-v1 --baseline-ai` with a new output path.
Seeds 1805–1810, six per pairing. Orders approximate two player accounts.
Headquarters follow the staff planner. Both sides use ordinary pace.
The scripts reuse sightings and friendly reports. A human can change plans more freely.

France sends three infantry divisions to Ulm, three toward Donauwörth,
both cavalry divisions through Neuburg to Munich, and reinforcements to
Günzburg. The alternative redirects the horse to Augsburg via Donauwörth.
Austria holds Ulm with two divisions through T5, guards the middle bridges,
contests Donauwörth with Ferdinand and Klenau, then retires in stages.
The two Austrian variants omit demolition or assign Klenau to Munich from T1.

## Original outcomes · v1

Scores and train counts are means. Supply loss measures the percentage
of living combat formation-hours without a link. Empty means zero stock.
Positive margins favour France.

| France | Austria | Games | French wins | Draws | French VP | Austrian VP | Margin | Trains sent | French cut % | French empty % | Austrian cut % | Austrian empty % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| raid | All AI | 24 | 24 | 0 | 97.27 | 50.98 | 46.3 | 1.21 | 1.63 | 0.37 | 2.75 | 0.02 |
| no-raid | All AI | 24 | 24 | 0 | 102.21 | 48.14 | 54.07 | 1.54 | 0.93 | 0.0 | 3.31 | 0.29 |
| All AI | defence | 24 | 8 | 0 | 71.12 | 84.13 | -13.01 | 4.83 | 1.63 | 0.31 | 9.21 | 4.95 |
| All AI | no-cuts | 24 | 5 | 0 | 68.96 | 85.6 | -16.64 | 5 | 1.5 | 0.35 | 6.23 | 2.74 |
| raid | defence | 6 | 6 | 0 | 109.42 | 40.53 | 68.88 | 1.33 | 0.34 | 0.0 | 0.87 | 0.0 |
| no-raid | defence | 6 | 6 | 0 | 113.77 | 37.48 | 76.28 | 1 | 0.0 | 0.0 | 0.8 | 0.0 |
| raid | no-cuts | 6 | 6 | 0 | 103.68 | 45.63 | 58.05 | 1.5 | 0.58 | 0.0 | 1.0 | 0.0 |
| raid | screen | 6 | 6 | 0 | 109.82 | 40.75 | 69.07 | 1.5 | 0.0 | 0.0 | 0.58 | 0.0 |
| raid | forward | 6 | 6 | 0 | 95.15 | 53.05 | 42.1 | 1 | 1.61 | 0.32 | 3.16 | 0.01 |
| no-raid | forward | 6 | 6 | 0 | 101.87 | 50.53 | 51.33 | 1.33 | 1.71 | 0.0 | 1.03 | 0.02 |
| forward | defence | 6 | 5 | 0 | 81.12 | 73.3 | 7.82 | 3.83 | 3.18 | 1.22 | 18.34 | 9.86 |
| forward | no-cuts | 6 | 3 | 0 | 76.08 | 76.67 | -0.58 | 4 | 3.26 | 1.41 | 6.01 | 1.3 |
| raid | interior | 6 | 6 | 0 | 102.02 | 47.05 | 54.97 | 1.5 | 1.22 | 0.0 | 2.49 | 0.0 |
| no-raid | interior | 6 | 6 | 0 | 96.12 | 53.02 | 43.1 | 2.17 | 0.39 | 0.0 | 4.17 | 1.0 |
| interior | defence | 6 | 1 | 0 | 60.72 | 94.18 | -33.47 | 5.67 | 1.26 | 0.0 | 4.93 | 2.46 |
| interior | no-cuts | 6 | 1 | 0 | 65.55 | 88.55 | -23.0 | 5.33 | 1.32 | 0.0 | 6.09 | 2.41 |
| raid | depth | 6 | 6 | 0 | 84.75 | 63.47 | 21.28 | 2 | 1.76 | 0.0 | 4.65 | 0.07 |
| no-raid | depth | 6 | 6 | 0 | 98.23 | 50.75 | 47.48 | 2 | 0.82 | 0.0 | 4.65 | 0.15 |
| depth | defence | 6 | 1 | 0 | 71.8 | 84.58 | -12.78 | 5.17 | 0.06 | 0.0 | 10.88 | 7.54 |
| depth | no-cuts | 6 | 0 | 0 | 67.13 | 89.5 | -22.37 | 5.33 | 0.04 | 0.0 | 11.34 | 7.12 |
| raid | offensive | 6 | 6 | 0 | 107.17 | 40.33 | 66.83 | 0.33 | 1.92 | 1.16 | 0.78 | 0.0 |
| no-raid | offensive | 6 | 6 | 0 | 112.62 | 38.27 | 74.35 | 0.67 | 0.78 | 0.0 | 3.44 | 0.02 |
| offensive | defence | 6 | 1 | 0 | 70.85 | 84.47 | -13.62 | 4.67 | 2.03 | 0.0 | 2.75 | 0.0 |
| offensive | no-cuts | 6 | 1 | 0 | 67.08 | 87.7 | -20.62 | 5.33 | 1.39 | 0.0 | 1.48 | 0.14 |

## Physical travel only

Repeat with `--ruleset napoleonic-v2`. On the same 120 cases the French
raid won all 24 against the local opponent (+56.5 VP on average), as did
the variant sending cavalry to Augsburg (+69.5). The scripted Austrian
defence won 15 of 24 against the local opponent. Against each other the
raid won five of six and the mean French lead fell from 68.9 to 14.3 VP.
French divisions on the raid against AI spent 0.82% of living formation
hours disconnected and none at zero stock. This tests the change in
physical timing in isolation, before capacity limits.

## Physical travel and transport limits · v3

Run `python3 -m tests.danube_strategies /tmp/transport.jsonl --ruleset napoleonic-v3 --baseline-ai`.
Pass the same file with `--report` to regenerate this table without playing again.
The percentages use all living combat formation-hours as denominator.
Short means still connected but receiving less than current consumption.
Low means below half of carried stock, regardless of connection. These
can overlap. Trains is the mean number of successful Austrian dispatches.

| France | Austria | Games | French wins | Draws | Mean French lead | Trains | French short % | Austrian short % | French low % | Austrian low % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| raid | AI | 24 | 24 | 0 | +61.7 | 0.88 | 41.74 | 33.75 | 3.00 | 8.61 |
| no-raid | AI | 24 | 24 | 0 | +68.9 | 0.46 | 36.18 | 33.67 | 2.28 | 4.19 |
| AI | defence | 24 | 10 | 0 | -10.2 | 4.33 | 22.98 | 15.26 | 1.64 | 7.22 |
| AI | no-cuts | 24 | 10 | 0 | -7.9 | 4.38 | 17.91 | 17.03 | 1.53 | 7.51 |
| raid | defence | 6 | 4 | 0 | +5.1 | 4.00 | 31.52 | 32.09 | 0.16 | 7.95 |
| no-raid | defence | 6 | 6 | 0 | +58.9 | 1.67 | 33.45 | 28.35 | 12.66 | 1.48 |
| raid | no-cuts | 6 | 5 | 0 | +10.5 | 4.00 | 28.45 | 31.55 | 1.50 | 5.31 |
| raid | screen | 6 | 6 | 0 | +64.8 | 1.50 | 38.23 | 30.87 | 3.32 | 2.52 |

The raid frequently draws on reserves against the AI, yet French stocks
fall below half for only 3% of formation-hours and reach zero for 0.06%.
Neither French script lost to any of the four Austrian AI plans. Changing
transport alone has left the Austrian opponent vulnerable.

Against the staged player defence, redirecting cavalry to Augsburg
produced a larger French lead in this sample while the French spent much
more time below half stock. Check whether the risk materialises before
or after the decisive objectives change hands. Six seeds per pairing
and fixed scripts cannot establish a dominant human strategy. Test a
second geography before tuning loads, victory points or starting forces.

## Austrian bridge defence after the introduction of local stores

Baseline with napoleonic-v3. The player confirmed the intended Donauwörth
post is **the bridge at 17,7**. Use the line variant for that comparison.

Run the 72 games with `python3 -m tests.bridge_trials --ruleset napoleonic-v3 --baseline-ai > /tmp/bridges.jsonl`.
Read the output with `python3 -m tests.bridge_trials --report /tmp/bridges.jsonl`.
Run `python3 -m tests.bridge_trials --ruleset napoleonic-v3 --bypass` for the isolated Günzburg move.

Seeds 1805–1808. Hold Ulm with Kerpen and Loudon, send Gyulay to the
Dillingen span and Gottesheim to Augsburg, then Munich on T10. Dig in at
each post. No demolition. Ferdinand forces on T1. He becomes a reserve
only when Klenau has four hours of preparation on the assigned post.
He responds to visible concentrations and eastern incursions. The script
keeps trying to take an assigned post if repelled. This can be costly.
It cannot reproduce the player's timing or judgement.

| Austrian orders | Wins vs AI | Mean Austrian lead | French entries at Günzburg bridge | At Neuburg bridge |
|---|---:|---:|---:|---:|
| bridge · Hohenzollern on span, contest Donauwörth town | 8/16 | −7.0 | 2/16 | 6/16 |
| town · Hohenzollern in town, contest Donauwörth town | 6/16 | −18.5 | 16/16 | 1/16 |
| line · defend both spans | 6/16 | −12.2 | 1/16 | 15/16 |

Entries count games with a living French combat unit on the span at
any replay interval. They include brief occupations. Deep counts games
with such a unit reaching row 12 or beyond. The AI row aggregates four
doctrines. The other two French plans use the earlier raid script, with
race diverting the starting cavalry to Donauwörth on T1. Each beat all
three Austrian scripts in all four seeds. Raid conceded Donauwörth town
on T1 against bridge and town. The AI held it at the end of T1 in all
48 games, which is consistent with Austria holding the span to its south.

For bridge, Austria won 4/4 each against depth and offensive and 0/4
each against forward and interior. Four seeds cannot establish a general
win rate. Recheck against a human save before changing scenario balance.

## Guard comparison · v4

Use `python3 -m tests.bridge_trials --variants line bank --ruleset napoleonic-v4 --baseline-ai`
and the same four seeds. Both openings send Ferdinand and Klenau to
the Donauwörth **span**. Only Hohenzollern's orders change.

| Defence | Austrian wins vs AI | Mean Austrian lead | Mean trains | French entries at Günzburg |
|---|---:|---:|---:|---:|
| line · defend span | 6/16 | −10.9 | 3.81 | 1/16 |
| bank · defend town | 5/16 | −7.4 | 4.00 | 16/16 |

In the isolated bypass test the column now meets resistance at hour 3
in both defended cases. Previously it skirted the town in 8 hours.
A guard can delay passage but can still be defeated. Both scripted
French counterplans won all four seeds apiece against either defence.

## Eastern cavalry screen · v5

Use `--ruleset napoleonic-v5 --variants watch screen --baseline-ai` with the bridge
trial. The two scripts hold the Donauwörth span and send Ferdinand to
20,7 after Klenau prepares there. From 20,7, watch places him in reserve
for Neuburg on approach. Screen checks for the same sightings at the
next planning boundary and sends an ordinary attack order. The response
also differs on arrival, as the reserve begins defending automatically.

| Austrian plan | Austrian wins vs AI | Mean Austrian lead | Mean trains | French units reached row 12 |
|---|---:|---:|---:|---:|
| watch | 10/16 | +12.3 | 4.31 | 12/16 |
| screen | 10/16 | +7.3 | 4.25 | 14/16 |

All 16 watch games against AI saw at least one release. Seven saw a
release after the first interval of a turn. Both scripted French plans
won all eight games apiece across the two defences. In those openings
the screen never triggered. Results combine readiness, deployment and
route choices. They do not isolate an inherent advantage to reserves.

## French river and departure planning · v5

Keep terrain, scores, deployments and rules constant. Compare the two
sets of AI orders with the same seeds, four doctrines and scripts.

```sh
python3 -m tests.bridge_trials --variants line watch screen --plans forward depth interior offensive --baseline-ai > /tmp/old.jsonl
python3 -m tests.bridge_trials --variants line watch screen --plans forward depth interior offensive > /tmp/new.jsonl
python3 -m tests.bridge_trials --report /tmp/old.jsonl
python3 -m tests.bridge_trials --report /tmp/new.jsonl
```

| Seeds 1805–1808 | Austrian wins before | After | Mean Austrian lead before | After | Mean trains after |
|---|---:|---:|---:|---:|---:|
| line | 6/16 | 3/16 | −10.9 | −11.3 | 3.44 |
| watch | 10/16 | 6/16 | +12.3 | −1.7 | 3.62 |
| screen | 10/16 | 5/16 | +7.3 | −3.5 | 3.56 |

Simply looking for another crossing often drew both assault divisions
away from a departure. Keeping a pair available for the next station
and sending horse ahead mattered. A third formation can threaten a
likely road when spare. The new watch results split sharply by doctrine.
Austria won 3/4 against forward and 3/4 against interior, with no wins
against depth or offensive. Every new game saw French entry at Neuburg.
This is a vulnerability to test with a human commander who can respond
earlier and adapt. It does not establish that one opening always wins.

For a separate check use `--variants line watch --first-seed 1820 --seeds 3`
in place of the three variants. Against line, Austrian wins went from
3/12 to 0/12 and mean lead from −10.5 to −16.4. Against watch, wins went
from 6/12 to 4/12 and lead from +11.4 to −5.8. These are scripted results
on one map. The independent river fixture also tests a mirrored approach,
hidden defenders, a walkable flank, a contested assault and a stalled axis.

## Austrian station defence · v5

Use a fresh output path for each set of orders.

```sh
python3 -m tests.danube_strategies /tmp/defence-old.jsonl --austrian-ai-only --seeds 4 --baseline-ai
python3 -m tests.danube_strategies /tmp/defence-new.jsonl --austrian-ai-only --seeds 4
```

| French cavalry destination · 1805–1808 | French wins before | After | Mean French lead before | After | Trains before | After |
|---|---:|---:|---:|---:|---:|---:|
| Munich via Neuburg | 16/16 | 10/16 | +59.9 | −1.8 | 0.81 | 3.81 |
| Augsburg via Donauwörth | 16/16 | 8/16 | +60.3 | +7.1 | 0.81 | 2.94 |

The first script won more often than it lost, yet the Austrian victories
were large enough to outweigh those wins. Against defence in depth,
France lost all four Munich raids and won three Augsburg attacks.
Against the offensive commander, France won all four Munich raids and
one Augsburg attack. The French orders in each pairing were unchanged.
Early cavalry protection at the last station comes at a cost elsewhere.

The separate check with `--first-seed 1820 --seeds 3` gave France 12/12
wins with each script before the change, then 8/12 with each. The mean
French lead fell from +61.5 to +2.4 via Neuburg and from +65.2 to +14.9
via Donauwörth. Defence in depth beat all three raids and lost all three
concentrations on Augsburg. This pattern warrants testing against players
who can change their plans once they spot the opposing cavalry.

## The race for the span

Run the following two commands. The 96 games share the same four seeds
and all three Austrian variants target **17,7**. In steady both march
normally. Line forces Ferdinand, while foot forces Klenau. Only the first
order changes. For the original town comparison, bridge and ordinary
still target 17,6.

```sh
python3 -m tests.bridge_trials --variants steady line foot --plans forward depth interior offensive raid race span sprint > /tmp/pace.jsonl
python3 -m tests.bridge_trials --report /tmp/pace.jsonl
```

| Against four AI doctrines | Ferdinand on span T1 | Klenau on span T1 | Klenau on span T2 | Austrian wins | Mean Austrian lead | Mean trains |
|---|---:|---:|---:|---:|---:|---:|
| steady | 8/16 | 0/16 | 16/16 | 2/16 | −12.2 | 3.50 |
| line | 8/16 | 0/16 | 16/16 | 3/16 | −11.3 | 3.44 |
| foot | 8/16 | 8/16 | 16/16 | 4/16 | −12.7 | 3.75 |

The occupancy columns count living formations on the bridge at the
**end** of a turn, including those in contact. AT-town-T1 records
ownership of the separate town. In all 48 AI games France held the
town at dusk on T1. Forward and interior kept Ferdinand off the bridge
on T1. He reached it against depth and offensive.

In the clear, Ferdinand reaches the bridge at +7h30 either way. The
two approach legs are already at the mounted speed limit. Crossing work
cannot be hurried. On seed 1805 against the raid, his fatigue at the
planning boundary was 2.72 at ordinary pace and 15.44 when forced.
The forecast measures fatigue on arrival, before any recovery. Klenau
can reduce +19h30 to +12h00 at the cost of arriving with 50 fatigue
and 10.5% straggling. Earlier arrival did not consistently translate
to a better score. Four seeds per doctrine give limited evidence.

The remaining 48 games use the scripted French raid with a different
first order for the starting cavalry. Raid goes east. Race goes to the
town. Span and sprint go directly to the bridge at ordinary and forced
pace respectively. Against both bridge challenges Ferdinand missed
the span on T1 and Klenau missed it on T2 across all 24 games. On
seed 1805 the two cavalry formations met on opposite approaches.
All three Austrian scripts keep trying to take the crossing, even
after a costly check. A human could abandon the attempt and contest
the road south instead.
