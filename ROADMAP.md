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
