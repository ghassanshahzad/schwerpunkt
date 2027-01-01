"""Crossing choices on an unnamed river, independent of the Ulm scenarios."""
import copy
import json
import unittest

from wargame import engine as e, river_ops
from tests.test_campaign import resolve


def theatre(reverse=False):
    # The map and formation identifiers can be mirrored without changing the problem.
    def point(q,r):
        return (10-q,8-r) if reverse else (q,r)
    tiles = []
    for x in range(11):
        for y in range(9):
            q,r = point(x,y)
            t = "plain" if x!=5 else "ford" if y in (1,4,7) else "river"
            tiles.append(dict(q=q,r=r,terrain=t))
    units = []
    for i,(x,y) in enumerate([(4,4),(3,4),(3,3),(2,5),(3,6),(1,2),(5,4),(10,8)]):
        q,r = point(x,y)
        uid = f"U{i}"
        units.append(dict(id=uid,name=uid,kind="infantry",side="blue" if i<6 else "red",
                          q=q,r=r,strength=100,max_strength=100,experience=60,cohesion=100,
                          morale=90,parent=None))
    q,r = point(9,3)
    sc = dict(id="river",name="River",description="Test",seed=7,width=11,height=9,
              hex_km=5,tick_minutes=30,turn_hours=12,max_turns=8,tiles=tiles,roads=[],units=units,
              sides={s:dict(name=s) for s in e.SIDES},
              objectives=[dict(q=q,r=r,name="Station",points=10)])
    return e.new_game(sc,doctrines={"blue":"forward"})


class PassageTests(unittest.TestCase):
    def test_defended_passage_receives_one_synchronised_pair(self):
        g = theatre()
        # Keep the current axis through a reported garrison.
        g["plans"]["blue"]["passage"]["gate"] = [5,4]
        orders = e.local_orders(g,"blue")
        pair = [o for o in orders if o.get("target")==[5,4]]
        self.assertEqual(len(pair),2)
        self.assertTrue(all(o["type"]=="attack" for o in pair))
        self.assertEqual(pair[0]["attack_tick"],pair[1]["attack_tick"])
        e.submit_orders(g,"blue",orders)

    def test_visible_centre_prompts_two_columns_and_probe(self):
        for reverse in (True,False):
            g = theatre(reverse)
            axis = g["plans"]["blue"]["passage"]
            self.assertIn(axis["gate"],[[5,1],[5,7]])
            orders = e.local_orders(g,"blue")
            marchers = [o for o in orders if axis["gate"] in o.get("path",[])]
            self.assertEqual(len(marchers),2)
            self.assertTrue(all(o["target"]==axis["target"] for o in marchers))
            self.assertTrue(any(o["type"]=="probe" and o["target"]==[5,4] for o in orders))
            self.assertEqual(len(orders),len({o["unit_id"] for o in orders}))
            e.submit_orders(g,"blue",orders)
            resolve(g)
            self.assertTrue(e.validate_state(g))

    def test_does_not_consult_hidden_defenders_orders_or_future_bridge_damage(self):
        g = theatre()
        other = copy.deepcopy(g)
        gate = g["plans"]["blue"]["passage"]["gate"]
        self.assertNotIn(gate,e.observation(g,"blue")["visible_hexes"])
        other["units"]["U7"].update(q=gate[0],r=gate[1])
        e.submit_orders(other,"red",[dict(type="defend",unit_id="U7")])
        e.update_intelligence(other,report=False)
        e.refresh_plans(other)
        self.assertEqual(e.observation(g,"blue"),e.observation(other,"blue"))
        self.assertEqual(e.local_orders(g,"blue"),e.local_orders(other,"blue"))
        self.assertNotIn("passage",e.observation(g,"red"))
        g["scenario"]["bridges"] = dict(cut_ticks=4,repair_ticks=6,
            sites=[dict(q=gate[0],r=gate[1],name="Span")])
        before = e.local_orders(g,"blue")
        g["bridge_damage"] = {f"{gate[0]},{gate[1]}":6}
        e.refresh_plans(g)
        self.assertEqual(before,e.local_orders(g,"blue"))

    def test_replan_when_nearby_scout_reports_the_hidden_garrison(self):
        g = theatre()
        gate = g["plans"]["blue"]["passage"]["gate"]
        g["units"]["U7"].update(q=gate[0],r=gate[1])
        g["units"]["U5"].update(q=4,r=gate[1])
        g["turn"] += 1
        e.update_intelligence(g,report=False)
        e.refresh_plans(g)
        self.assertNotEqual(g["plans"]["blue"]["passage"]["gate"],gate)

    def test_checked_axis_changes_after_two_turns_and_survives_save(self):
        g = theatre()
        old = g["plans"]["blue"]["passage"]["gate"]
        g["turn"] += 1
        e.refresh_plans(g)
        self.assertEqual(g["plans"]["blue"]["passage"]["gate"],old)
        other = json.loads(json.dumps(g))
        self.assertTrue(e.validate_state(other))
        for game in (g,other):
            game["turn"] += 1
            e.refresh_plans(game)
            self.assertNotEqual(game["plans"]["blue"]["passage"]["gate"],old)
        self.assertEqual(e.local_orders(g,"blue"),e.local_orders(other,"blue"))
        other["plans"]["blue"]["passage"]["gate"] = [1,1]
        with self.assertRaises(e.RuleError):
            e.validate_state(other)

    def test_only_real_river_barriers(self):
        g = theatre()
        for t in g["scenario"]["tiles"]:
            if (t["q"],t["r"])==(5,0):
                t["terrain"]="plain"
        e.refresh_plans(g)
        self.assertNotIn("passage",g["plans"]["blue"])
        self.assertFalse(river_ops.banks(e.maps(g)[0])[1])
        self.assertEqual(e.local_orders(g,"blue",adapt=False),e.local_orders(g,"blue"))
