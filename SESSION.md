# Crossroads · 27 December 2026

## End-of-day review

The biggest change is that a player can follow a decision through the turn.
Preview the routes, set a common attack time, watch the approach and inspect
the fight. The latest turn survives a save and each side gets its own view.
The fixed map, right-click orders, multi-selection and contextual help make
that sequence easier to use.

The new choices interact. Two stacked divisions can coordinate, but need
different approaches to flank. A tired division can hold to recover quickly
or prepare its position while recovering fatigue more slowly. Retreat now accounts for
nearby threats. The local opponent can rest and defend, but its movement
orders still use March, so it gives limited practice against timed assaults.

The last run passed 40 tests. Headless Firefox exercised grouped orders,
battle reports, playback, skipping and Defend. Balance and the readability
of a busy turn at 4× still need human playtesting.

## 28 December · proposed sequence

1. Replay the central crossing. Use the same seed and starting save for
   immediate, synchronised and flanking attacks. Record first contact,
   reinforcements, losses, retreat hex and who actually occupies the crossing.
   Repeat against Hold and four hours of Defend. Check whether resting a
   tired reserve is worth giving up the preparation bonus.
2. Check two rules edge cases. A late Probe currently uses the age of the
   whole engagement and can leave before fighting. Changing Defend to March
   and back during planning discards preparation before time advances.
   Decide the intended behaviour and add regression tests alongside fixes.
3. Make the replay easier to read if the crossing test warrants it. Try a
   short pause at first contact and retreat, with a one-line explanation.
   Keep Skip, manual playback and side-filtered reports.
4. Prototype zones of control. Start with movement between adjacent hexes
   threatened by the same enemy division. Test bypass, withdrawal, HQs,
   congestion and hidden enemies. Check that route previews cannot reveal
   unseen troops. Compare the same crossing runs before tuning penalties.

Keep command delays, reconnaissance and supply for later passes. Preserve
manual orders and deterministic resolution throughout.
