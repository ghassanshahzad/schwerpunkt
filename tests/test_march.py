import json
import unittest

from tests.test_engine import mini, order
from tests.test_campaign import resolve
from wargame import engine as e


def column():
    g = mini()
    g["units"]["R"].update(q=4, r=4)
    g["units"]["C"] = dict(g["units"]["B"], id="C", name="Rear division")
    g["scenario"].update(roads=[[[1,2],[2,2]],[[2,2],[3,2]]], column_ticks=5, turn_hours=2)
    return g


class ColumnTests(unittest.TestCase):
    def test_spacing_survives_turn_and_save_and_only_appears_in_friendly_reports(self):
        g = column()
        for uid in ("B","C"):
            order(g, "blue", uid, (3,2))
        resolve(g)
        self.assertEqual(e.pos(g["units"]["B"]), (2,2))
        self.assertEqual(e.pos(g["units"]["C"]), (1,2))
        self.assertEqual(g["units"]["C"]["order"]["column_wait"], 2)
        self.assertNotIn("column ahead", str(e.observation(g, "red")))
        self.assertNotIn("traffic", e.observation(g, "blue"))
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        resolve(restored)
        resolve(g)
        self.assertEqual(g, restored)
        self.assertEqual(e.pos(g["units"]["C"]), (2,2))
        self.assertNotIn("column_wait", g["units"]["C"]["order"])
        self.assertEqual(sum("column ahead" in ev["message"] for ev in g["events"]), 1)

    def test_two_assaults_still_go_in_together(self):
        g = column()
        g["units"]["R"].update(q=2, r=2)
        for uid in ("B","C"):
            order(g, "blue", uid, (2,2), "attack")
        resolve(g)
        self.assertEqual(e.engagement_of(g, "B")["members"]["blue"], ["B","C"])
        self.assertFalse(g["traffic"])

    def test_opposite_directions_and_parallel_cross_country(self):
        g = column()
        g["units"]["C"]["q"] = 2
        order(g, "blue", "B", (2,2))
        order(g, "blue", "C", (1,2))
        resolve(g)
        self.assertEqual(len(g["traffic"]), 2)
        g = column()
        g["scenario"]["turn_hours"] = 3
        for uid in ("B","C"):
            order(g, "blue", uid, (1,1))
        resolve(g)
        self.assertEqual(len(e.occupancy(g)[(1,1)]), 2)

    def test_invalid_saved_traffic(self):
        g = column()
        for record in (["red",[1,2],[2,2],5], ["red",[1,2],[4,4],1]):
            g["traffic"] = [record]
            with self.assertRaises(e.RuleError):
                e.validate_state(g)


class EnduranceTests(unittest.TestCase):
    def test_forced_night_and_elapsed_schedule(self):
        g = column()
        g["scenario"].update(endurance=True, start="1805-10-11T18:00", turn_hours=12)
        u = g["units"]["B"]
        u.update(fatigue=58)
        data = dict(type="attack", unit_id="B", target=[3,2], compare_pace=True)
        result = e.preview_route(g,"blue",data)
        self.assertEqual(result["minutes"], (6 + 8) * 30)
        plan = result["forced_estimate"]
        self.assertEqual(plan["minutes"], (4 + 6) * 30)
        with self.assertRaises(e.RuleError):
            e.submit_orders(g, "blue", [dict(data, forced=True, attack_tick=9)])
        e.submit_orders(g, "blue", [dict(data, forced=True, attack_tick=10)])
        resolve(g)
        frame = next(f for f in g["replay"]["blue"] if e.pos(f["units"][0]) == (3,2))
        self.assertEqual(frame["tick"], 10)
        for field in ("fatigue","straggling"):
            self.assertEqual(frame["units"][0][field], plan[field])
        self.assertEqual(u["straggling"], 0)

    def test_forced_steps_persist_through_save_and_dawn(self):
        g = column()
        g["scenario"].update(endurance=True, turn_hours=1)
        u = g["units"]["B"]
        u.update(fatigue=59)
        order(g,"blue","B",(2,2))
        resolve(g)
        self.assertEqual(u["order"]["step_work"],3)
        g = json.loads(json.dumps(g))
        e.validate_state(g)
        resolve(g)
        self.assertEqual(e.pos(g["replay"]["blue"][1]["units"][0]), (2,2))

    def test_exit_only_counts_present_strength(self):
        from tests.test_breakout import escape
        g = escape()
        g["scenario"]["endurance"] = True
        u = g["units"]["R"]
        u.update(straggling=10,in_supply=False)
        e.rest_or_prepare(g,u)
        self.assertEqual(u["straggling"],10)
        self.assertEqual(e.combat_modifiers(u,"plain",False)["stragglers"], .9)
        order(g,"red","R",(4,2),"exit")
        resolve(g)
        self.assertEqual(g["escaped"]["R"]["strength"],67.5)
        self.assertEqual(e.scores(g)["red"]["breakout"],54)

    def test_ordinary_maps_and_non_marches_reject_forcing(self):
        g = column()
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[dict(unit_id="B",type="march",forced=True,target=[2,2])])
        g["scenario"]["endurance"] = True
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[dict(unit_id="B",type="defend",forced=True)])
