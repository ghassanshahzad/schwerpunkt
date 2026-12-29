"""Delivery, interruption and information boundaries at a one-ford river."""
import copy
import json
import unittest

from wargame import engine as e, supply
from wargame.server import Session


def crossing():
    sc = Session().scenario
    tiles = [dict(q=q, r=r, terrain="plain" if q != 4 else "ford" if r == 1 else "river")
             for q in range(10) for r in range(3)]
    base = dict(kind="infantry", strength=100, max_strength=100, experience=60,
                cohesion=80, morale=80, parent=None)
    sc.update(width=10, height=3, tiles=tiles, roads=[], turn_hours=12,
              objectives=[dict(q=8, r=1, name="Junction", points=20)],
              units=[dict(base, id="B", name="Blue", side="blue", q=8, r=1),
                     dict(base, id="R", name="Red", side="red", q=5, r=1)],
              supply={"blue": [[0, 1]], "red": [[9, 2]], "range_ticks": 60})
    return e.new_game(sc)


class SupplyTests(unittest.TestCase):
    def test_enemy_screen_blocks_ford_until_friendly_screen_arrives(self):
        g = crossing()
        u = g["units"]["B"]
        self.assertFalse(u["in_supply"])
        # Enemy controls the ford and the road east of it. Screen both approaches.
        g["units"]["R"].update(q=4, r=2)
        network = supply.Network(g)
        network.deliver(g)
        self.assertEqual(u["supply"], 98)
        g["units"]["B2"] = dict(u, id="B2", q=4)
        g["units"]["B3"] = dict(u, id="B3", q=5)
        network.deliver(g)
        self.assertEqual((u["supply"], u["in_supply"]), (100, True))
        self.assertTrue(any("restored" in ev["message"] for ev in e.observation(g, "blue")["events"]))
        g["units"]["R"].update(q=0, r=1)
        network.deliver(g)
        self.assertFalse(u["in_supply"])
        g["units"]["R"]["kind"] = "corps"
        network.deliver(g)
        self.assertTrue(u["in_supply"])

    def test_cut_is_visible_without_leaking_an_unseen_blocker(self):
        g = crossing()
        first = e.observation(g, "blue")
        self.assertFalse(first["contacts"])
        self.assertNotIn("supply_route", first["units"][0])
        g["units"]["R"].update(q=0)
        e.update_intelligence(g)
        supply.Network(g).deliver(g, initial=True)
        self.assertEqual(e.observation(g, "blue"), first)
        g["units"]["R"].update(q=6)
        e.update_intelligence(g)
        self.assertNotIn("supply", e.observation(g, "blue")["contacts"][0])

    def test_unseen_detour_does_not_redraw_projected_route(self):
        g = crossing()
        u = g["units"]["R"]
        u.update(q=1, r=2)
        network = supply.Network(g)
        network.deliver(g, initial=True)
        report = e.observation(g, "blue")["units"][0]
        self.assertTrue(report["in_supply"])
        self.assertIn([1, 1], report["supply_route"])
        self.assertNotIn((1, 1), network.trace("blue", {(8, 1)}, {(1, 2)}))

    def test_deliveries_scale_with_clock_and_replay(self):
        g = crossing()
        for side in e.SIDES:
            e.commit(g, side)
        e.resolve_turn(g)
        self.assertEqual(g["units"]["B"]["supply"], 52)
        self.assertEqual(g["replay"]["blue"][1]["units"][0]["supply"], 98)
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        self.assertEqual(g, restored)
        g["scenario"]["tick_minutes"] = 60
        g["units"]["R"]["strength"] = 0
        supply.Network(g).deliver(g)
        self.assertEqual(g["units"]["B"]["supply"], 60)

    def test_shortage_changes_power_and_rest_without_banning_orders(self):
        g = crossing()
        unit = g["units"]["B"]
        unit.update(fatigue=50, supply=0)
        fresh = dict(unit, supply=100)
        self.assertAlmostEqual(e.power(unit, "plain", True) / e.power(fresh, "plain", True), .65)
        e.rest_or_prepare(g, unit)
        e.rest_or_prepare(g, fresh)
        self.assertEqual((unit["fatigue"], fresh["fatigue"]), (49.5, 48))
        self.assertLess(unit["cohesion"], fresh["cohesion"])
        self.assertLess(unit["morale"], fresh["morale"])
        e.submit_orders(g, "blue", [dict(unit_id="B", type="attack", target=[7, 1])])

    def test_road_cost_and_alternative_source(self):
        g = crossing()
        g["units"]["R"]["strength"] = 0
        sc = g["scenario"]
        sc["supply"]["range_ticks"] = 25
        supply.Network(g).deliver(g)
        self.assertFalse(g["units"]["B"]["in_supply"])
        sc["roads"] = [[[i, 1], [i+1, 1]] for i in range(8)]
        supply.Network(g).deliver(g)
        self.assertTrue(g["units"]["B"]["in_supply"])
        sc["roads"] = []
        sc["supply"]["blue"].append([9, 0])
        supply.Network(g).deliver(g)
        self.assertTrue(g["units"]["B"]["in_supply"])
        sc["supply"]["blue"].append([4, 0])
        with self.assertRaises(e.RuleError):
            e.validate_state(g)

    def test_offline_scenario_and_browser_save_upgrade(self):
        session = Session()
        saved = copy.deepcopy(session.game)
        del saved["scenario"]["supply"]
        for u in saved["units"].values():
            u.pop("supply", None)
            u.pop("in_supply", None)
        self.assertNotIn("supply", e.observation(saved, "blue")["scenario"])
        view = session.action("/api/load", {"save": saved})
        self.assertTrue(all(u["supply"] == 100 for u in view["units"] if e.regular(u)))
        saved["units"]["B-D1"]["supply"] = -1
        with self.assertRaises(e.RuleError):
            e.validate_state(saved)

    def test_opponent_regroups_or_protects_a_threatened_depot(self):
        game = Session().game
        unit = game["units"]["B-D2"]
        unit.update(in_supply=False, supply=40)
        e.refresh_plans(game)
        orders = e.local_orders(game, "blue")
        retreat = next(o for o in orders if o["unit_id"] == unit["id"])
        self.assertEqual((retreat["type"], retreat["stance"]), ("march", "cautious"))
        game["units"]["R-D2"].update(q=1, r=7)
        e.update_intelligence(game)
        e.refresh_plans(game)
        self.assertEqual(game["plans"]["blue"]["phase"], "resupply")
        orders = e.local_orders(game, "blue")
        self.assertTrue(any(o.get("target") == [1, 7] for o in orders))
        e.submit_orders(game, "blue", orders)
