"""Regression positions from The Long Hook, played with ordinary legal orders."""
import json
import unittest
from pathlib import Path

from wargame import engine as e, operations


def opening(blue="forward", red="depth"):
    scenario = e.load_scenario(Path(__file__).resolve().parents[1] / "scenarios/long-hook.json")
    return e.new_game(scenario, 17, doctrines={"blue": blue, "red": red})


class OperationsTests(unittest.TestCase):
    def test_guard_openings_differ_and_remain_private(self):
        openings = set()
        baseline = e.observation(opening(), "blue")
        for style in operations.DOCTRINES:
            g = opening(red=style)
            self.assertEqual(e.observation(g, "blue"), baseline)
            orders = e.local_orders(g, "red")
            openings.add(tuple(sorted((o["unit_id"], o["type"], tuple(o.get("target", []))) for o in orders)))
            e.submit_orders(g, "red", orders)
        self.assertEqual(len(openings), 4)

    def test_take_tollhouse_and_press_on_or_counterattack(self):
        g = opening()
        reserve = g["plans"]["red"]["reserve"]
        self.assertTrue(reserve)
        g["units"]["R-D1"].update(q=7, r=7)
        for uid in ("B-D1", "B-D2"):
            g["units"][uid].update(q=6, r=7)
        g["turn"] += 1
        e.update_intelligence(g)
        e.refresh_plans(g)
        blue, red = (g["plans"][side] for side in e.SIDES)
        self.assertEqual((blue["phase"], blue["focus"]), ("exploit", [10, 7]))
        self.assertEqual((red["phase"], red["focus"]), ("counterattack", [6, 7]))
        self.assertIsNone(red["reserve"])
        orders = e.local_orders(g, "red")
        self.assertEqual(sum(o["type"] == "attack" for o in orders), 2)
        e.submit_orders(g, "red", orders)
        march = e.local_orders(g, "blue")
        self.assertTrue(any(o.get("target") == [10, 7] and o["unit_id"] in ("B-D1", "B-D2")
                            for o in march))
        e.submit_orders(g, "blue", march)

    def test_flank_alarm_releases_reserve(self):
        g = opening()
        g["units"]["B-D5"].update(q=13, r=7)
        g["units"]["B-K"].update(q=15, r=6)
        e.update_intelligence(g)
        e.refresh_plans(g)
        red = g["plans"]["red"]
        self.assertEqual((red["phase"], red["focus"], red["reserve"]), ("relieve", [14, 7], None))
        self.assertTrue(any(o.get("target") == [14, 7] for o in e.local_orders(g, "red")))

    def test_reserve_covers_both_rear_objectives_from_the_road(self):
        g = opening(red="interior")
        reserve = g["plans"]["red"]["reserve"]
        move = next(o for o in e.local_orders(g, "red") if o["unit_id"] == reserve)
        self.assertEqual(move["target"], [12, 7])
        self.assertLessEqual(e.preview_route(g, "red", move)["minutes"], 720)

    def test_pressured_winning_line_takes_priority_over_a_lost_outpost(self):
        g = opening(red="interior")
        g["units"]["R-D1"].update(q=7)
        g["units"]["B-D1"].update(q=6)
        g["units"]["R-D2"].update(q=10, r=7)
        g["units"]["B-D3"].update(q=9, r=8)
        g["units"]["B-D6"].update(q=10, r=6)
        g["turn"] += 1
        e.update_intelligence(g)
        e.refresh_plans(g)
        self.assertIn([10, 7], g["plans"]["red"]["protect"])
        orders = {o["unit_id"]: o for o in e.local_orders(g, "red")}
        for uid in ("R-D2", "R-D3"):
            self.assertEqual(orders[uid]["type"], "defend")
        self.assertFalse(any(o.get("target") == [6, 7] for o in orders.values()))
        # A quiet flank frees the same troops to pursue the counterattack.
        g["units"]["B-D3"].update(q=2, r=8)
        g["units"]["B-D6"].update(q=7, r=4)
        e.update_intelligence(g)
        e.refresh_plans(g)
        self.assertFalse(g["plans"]["red"].get("protect"))

    def test_quiet_garrison_can_move_when_behind_on_final_turn(self):
        g = opening()
        g["turn"] = g["scenario"]["max_turns"]
        g["units"]["B-D1"].update(q=6, r=7)
        g["units"]["R-D1"].update(q=12, r=8)
        g["units"]["R-D2"].update(q=13, r=8)
        for uid, u in g["units"].items():
            if u["side"] == "blue" and uid != "B-D1" and e.regular(u):
                u["strength"] = 0
        e.update_control(g)
        e.update_intelligence(g)
        e.refresh_plans(g)
        orders = e.local_orders(g, "blue")
        action = next(o for o in orders if o["unit_id"] == "B-D1")
        self.assertEqual(action["target"], [10, 7])
        e.submit_orders(g, "blue", orders)

    def test_retake_empty_outpost_while_protecting_main_line(self):
        g = opening()
        g["units"]["R-D1"].update(q=7, r=7, cohesion=30)
        g["units"]["B-D1"].update(q=6, r=7)
        e.update_control(g)
        g["units"]["B-D1"].update(q=4, r=7)
        g["units"]["B-D6"].update(q=10, r=6)
        e.update_intelligence(g)
        e.refresh_plans(g)
        self.assertIn([10, 7], g["plans"]["red"]["protect"])
        orders = e.local_orders(g, "red")
        march = next(o for o in orders if o["unit_id"] == "R-D1")
        self.assertEqual((march["type"], march["target"]), ("march", [6, 7]))
        e.submit_orders(g, "red", orders)

    def test_private_plan_survives_save_and_legacy_fallback(self):
        g = opening("interior")
        initial = e.local_orders(g, "blue")
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        self.assertEqual(e.local_orders(restored, "blue"), initial)
        restored["units"]["R-K"].update(q=16, strength=1)
        e.update_intelligence(restored)
        e.refresh_plans(restored)
        self.assertEqual(e.local_orders(restored, "blue"), initial)
        del restored["plans"]
        e.validate_state(restored)
        e.submit_orders(restored, "blue", e.local_orders(restored, "blue"))
