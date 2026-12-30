# Ulm · October 1805

**06:00 on 11 October to 18:00 on 16 October**

Eleven alternating day and night turns. One hex represents roughly 4 km.
Choose **New game → Ulm · October 1805** or start a fixed game with

```sh
python3 run.py --scenario scenarios/ulm.json --seed 1805
```

## Army of Germany

Your goal is to save the field army. Select combat divisions, then choose
**Plot exit** for **Geislingen** (8,0) or **Heidenheim** (17,0). The plot
shows travel to the road. Once there, one formation per road can pass at a time.
Allow eight hours per formation. Watch the order detail for progress, and expand **Saved**
in Objectives to check who got through. A battle pauses passage. Replacing
the order discards the work. Use March to post a guard on an exit.

The shortest route west runs through Dornstadt. The eastern road passes
Albeck and Langenau. One column can occupy a pursuer while a second takes
a different road. You can shift-click a waypoint to avoid a jam or a known
roadblock. Keeping a rear guard at Ulm costs strength that might otherwise
get away. Its job is to buy time and keep the Danube between the French
and the retreating army.

At the end of turns 1, 2 and 3, a supplied combat formation in Ulm
can dispatch a wagon train. Routed and shattered units cannot do so.
Use the **Supply** overlay to look for a link to the north. Stored
rations will keep a guard fighting after the line is cut, but cannot
take wagons through enemy positions. Check the three receipts under
Objectives before committing to another night.

## Grande Armée

Dupont begins at Albeck, on the north bank and beyond easy reach of Ney.
Choose whether to bar a road, seek contact with the Austrian advance or
fall back on support. Look at the distance from the southern columns to
the exits before ordering everyone against Ulm. Diverting troops north
through Günzburg may cost less time than fighting over Elchingen.

Klein starts two hexes south of the Ulm crossing at 7,12. His dragoons
cover six road hexes in the time it takes infantry to cover four.
A pursuit straight up the road can put them behind the column. Try
cutting across to a junction while Dupont screens the other exit.
You can instead keep cavalry beside an enemy formation with **Reserve
for pursuit**. If the enemy retreats uncovered onto plains or hills, the
cavalry pursue. Leave an organised infantry reserve near your own line
to screen a reverse. Supplies move at their usual pace, and the mounted bonus disappears
when entering a bridge hex.

Watch **Reinforcements** for Suchet, the foot dragoons, reserve cavalry and elements
of II Corps. If an entry is blocked, the column must wait until another
planning interval. Keep an eye on the eastern roads and use **Supply** to
check how far your own pursuit can go.

## A first experiment at Elchingen

Start as Austria. Select **Gyulay** at 10,9 and order **Demolish** at the
bridge (10,10). Resolve with the local opponent. Watch the crossing in
replay. Did a column get onto the span before the work finished? If it
closed, did the French come through later or take a different route?
Compare with sending Gyulay out immediately. The delay costs a division's
time. Even an open bridge does little for the French if the far bank is
still held in strength.

As France, **Loison** can march across a damaged bridge to carry out the
repair and continue. **Repair** alone keeps him south of the river.
Damaged spans interrupt supply. The bridge report shows the last observed
state and the daylight hours of work outstanding.

## What counts

| Stake | Points |
| --- | ---: |
| Ulm | 18 |
| Elchingen | 6 |
| Albeck | 4 |
| Günzburg | 4 |
| Austrian breakout and French containment, shared | 100 |
| Ulm wagons, shared | 3 × 13 |
| Preservation, each army separately | Up to 30 |

Every 10% of original Austrian combat strength that escapes gives Austria
10 of the 100 points. France takes the balance. Losses on the way count,
and departing formations still contribute to preservation. Both sides
can keep captured objectives without a garrison. France scores for each
missed train. With France holding all four towns and equal preservation,
Austria needs more than **85.5%** of its strength through with no trains,
**72.5%** with one, **59.5%** with two or **46.5%** with all three.
Keeping Ulm itself lowers each threshold by 18 percentage points. Scores
round to tenths. A concession or early collapse can leave trains unplayed.
At each turn boundary play ends if either army has no combat troops left
or due to arrive, or if even a complete reversal of the remaining stakes
cannot change the winner. The score records actual control at that point.
Use **Concede…** in planning to accept defeat earlier.

## Historical basis and limits

The trains, the march intervals and the staggered commitment of the French
columns model competing demands. Their values and timing are design
assumptions.

The operation opens on the day of Haslach–Jungingen. The French had
shifted much of their strength south of the Danube. Dupont's exposed
division faced an Austrian opportunity to escape north. The disagreement
over Ney's dispositions is central to the opening. See
[Wayne Hanley, *The Ulm Campaign of 1805 · Ney v. Murat*, pp. 6–8](https://www.researchgate.net/publication/373092927_The_Ulm_Campaign_of_1805_Ney_v_Murat)
and the [campaign account of Haslach and Ulm](https://www.napoleon-empire.org/en/battles/ulm.php).

On 14 October Ney's men had to restore the damaged crossing at Elchingen
under opposition. Werneck's move towards Heidenheim and the later pursuit
also extended beyond the area shown here. See the
[account of Elchingen](https://www.napoleon-empire.org/en/battles/elchingen.php)
and the [Australian Army Journal campaign study](https://researchcentre.army.gov.au/sites/default/files/aaj_039_aug_1952_0_0.pdf#page=39).
The game stops before the historical capitulation on 20 October. No
engagement, decision to retire or surrender is scripted.

Names and relative formation sizes draw on the
[Planète Napoléon order of battle, pp. 1–3](https://www.planete-napoleon.com/docs/1805.OBD.ULM.pdf).
The counters cover selected forces. Austrian wings use the corps command
rules, Mack directs the army, Ferdinand represents a composite mounted
column, and Murat stands in for overall French direction. The arrival of a
counter represents its availability to this operation. Exact locations,
entry times, preparedness, combat strengths and staff ranges are design
estimates. Strength points are abstract.

The original map compresses the river, road junctions and surrounding
heights. Each of three crossings is represented by one bridge hex. All
start intact. Damage is a choice during play, with two hours for demolition
and five for repair by day. The Geislingen alternative is a player option. Reaching either
edge represents an escape from the immediate cordon. The game does not
resolve pursuit beyond it. Supply endpoints, passage rates, the night
penalty and victory weights are prototype choices. The operation leaves
out peripheral forces, detailed fortress works, the wider campaign and
negotiations.
