# The Turning Movement · paired playtests before scale correction

Run `python3 -m tests.danube_strategies /tmp/danube.jsonl --ruleset napoleonic-v1` with a new output path.
Seeds 1805–1810, six per pairing. Orders approximate two player accounts.
Headquarters follow the staff planner. Both sides use ordinary pace.
The scripts reuse sightings and friendly reports. A human can change plans more freely.

France sends three infantry divisions to Ulm, three toward Donauwörth,
both cavalry divisions through Neuburg to Munich, and reinforcements to
Günzburg. The alternative redirects the horse to Augsburg via Donauwörth.
Austria holds Ulm with two divisions through T5, guards the middle bridges,
contests Donauwörth with Ferdinand and Klenau, then retires in stages.
The two Austrian variants omit demolition or assign Klenau to Munich from T1.

## Outcomes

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
