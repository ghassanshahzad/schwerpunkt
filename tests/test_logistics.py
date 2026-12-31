"""Transport constraints, current use, stock flows and information boundaries."""
import copy
import json
import unittest

from tests.test_campaign import resolve
from tests.test_supply import crossing
from tests.test_travel import march_game
from wargame import engine as e, logistics, supply
from wargame.server import ROOT


def freight():
    return json.loads((ROOT/"rulesets/napoleonic-v3.json").read_text())["logistics"]


def corridor():
    game = crossing()
    cfg = freight()
    cfg["capacity"].update(depot=500,road=500,track=500,crossing=6)
    game["scenario"].update(logistics=cfg,hex_km=4)
    game["units"]["R"].update(q=9,r=0,kind="army")
    game["units"]["C"] = copy.deepcopy(dict(game["units"]["B"], id="C",q=7))
    supply.Network(game).deliver(game,initial=True)
    return game


class FreightTests(unittest.TestCase):
    def test_deficit_at_an_open_crossing_and_recovery(self):
        g = corridor()
        net = supply.Network(g)
        a,b = (g["units"][i] for i in "BC")
        for _ in range(4):
            net.deliver(g,activities={"B":"march","C":"march"})
        self.assertTrue(a["in_supply"])
        self.assertEqual(a["supply"], 96)
        self.assertEqual(b["supply"], 96)
        self.assertEqual(a["freight"],dict(activity="march",received=3,used=5))
        net.deliver(g)
        self.assertEqual(a["supply"],96.5)
        b.update(q=2)
        net.deliver(g)
        self.assertEqual(a["supply"],98.5)
        self.assertNotIn("limit",a["freight"])

    def test_fairness_under_permutation_and_weight(self):
        g = corridor()
        g["units"]["B"]["strength"] = 50
        g["units"]["C"]["kind"] = "cavalry"
        reverse = copy.deepcopy(g)
        reverse["units"] = dict(reversed(list(reverse["units"].items())))
        for game in (g,reverse):
            supply.Network(game).deliver(game,activities=dict(B="battle",C="battle"))
            self.assertEqual([game["units"][i]["freight"]["received"] for i in "BC"], [3,3])
        self.assertEqual(g["units"],reverse["units"])

    def test_free_branch_can_use_residual_capacity(self):
        depot,span = ("depot",(0,1)),("crossing",(4,1))
        routes = {"A":{depot:1,span:1},"B":{depot:1,span:1},"C":{depot:1}}
        remaining = {depot:12,span:4}
        actual,limited = logistics.distribute(dict(A=10,B=10,C=10),routes,remaining)
        self.assertEqual(actual,dict(A=2,B=2,C=8))
        self.assertEqual(limited,dict(A=span,B=span,C=depot))
        self.assertEqual(remaining,{depot:0,span:0})

    def test_consumption_precedes_replenishment(self):
        g = corridor()
        g["units"]["B"]["supply"] = 30
        supply.Network(g).deliver(g,activities=dict(C="work"))
        self.assertEqual(g["units"]["B"]["supply"],30)
        self.assertEqual(g["units"]["C"]["supply"],100)

    def test_known_route_warning_and_hidden_interdiction(self):
        g = corridor()
        for uid in "BC":
            e.submit_orders(g,"blue",[dict(unit_id=uid,type="march",target=[6,1])])
        obs = e.observation(g,"blue")
        self.assertEqual(obs["units"][0]["freight_estimate"]["limit"],["crossing",[4,1]])
        self.assertNotIn("freight_estimate",g["units"]["B"])
        for q in (0,1):
            g["units"]["R"].update(kind="infantry",q=q,r=1)
            e.update_intelligence(g,report=False)
            supply.Network(g).deliver(g,initial=True)
            view = e.observation(g,"blue")
            for u in view["units"]:
                self.assertNotIn("freight_estimate",u)
                self.assertNotIn("supply_route",u)
            if q == 0:
                first = view
            else:
                self.assertEqual(first,view)

    def test_distance_limits_dispatch_and_different_depots_work_independently(self):
        g = corridor()
        cfg = g["scenario"]["logistics"]
        cfg["capacity"].update(depot=6,crossing=500)
        cfg["haul_km"] = 32
        g["units"]["C"].update(strength=0)
        supply.Network(g).deliver(g,activities=dict(B="march"))
        self.assertEqual(g["units"]["B"]["freight"]["received"],3)
        g["scenario"]["supply"]["blue"].append([8,1])
        g["units"]["C"].update(q=0,strength=100)
        supply.Network(g).deliver(g,activities=dict(B="march",C="march"))
        self.assertEqual([g["units"][i]["freight"]["received"] for i in "BC"],[6,5])  # B also replenishes.

    def test_one_tick_work_and_arrival_match_replay_and_resume(self):
        g = march_game(4)
        g["scenario"]["logistics"] = freight()
        e.submit_orders(g,"blue",[dict(unit_id="B-D1",type="march",target=[2,7],forced=True)])
        e.submit_orders(g,"red",[dict(unit_id="R-D1",type="defend")])
        resolve(g)
        frames = g["replay"]
        def mode(side,t):
            return frames[side][t]["units"][0]["freight"]["activity"]
        self.assertEqual([mode("blue",t) for t in (1,2,3)], ["forced","forced","rest"])
        self.assertEqual([mode("red",t) for t in (8,9)], ["work","rest"])
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        resolve(restored)
        resolve(g)
        self.assertEqual(g,restored)

    def test_reject_invalid_models(self):
        for value in [True,0,-2,"4",float("inf")]:
            g = corridor()
            g["scenario"]["logistics"]["capacity"]["depot"] = value
            with self.assertRaises(e.RuleError):
                e.validate_state(g)

    def test_alternative_crossing_and_damaged_span(self):
        g = corridor()
        sc = g["scenario"]
        next(t for t in sc["tiles"] if e.pos(t)==(4,2))["terrain"] = "ford"
        sc["bridges"] = dict(cut_ticks=4,repair_ticks=10,sites=[
            dict(q=4,r=1,name="North"),dict(q=4,r=2,name="South")])
        net = supply.Network(g)
        net.deliver(g,activities=dict(B="march",C="march"))
        self.assertEqual([g["units"][i]["supply"] for i in "BC"],[100,100])
        for uid in "BC":
            e.submit_orders(g,"blue",[dict(unit_id=uid,type="march",target=[6,1])])
        routes = [u["supply_route"] for u in e.observation(g,"blue")["units"]]
        self.assertEqual(sorted(p for r in routes for p in r if p[0]==4), [[4,1],[4,2]])
        g["bridge_damage"] = {"4,2":10}
        net.deliver(g,activities=dict(B="march",C="march"))
        self.assertEqual([g["units"][i]["supply"] for i in "BC"],[99,99])
        # Neither counter sees the far crossing. Estimates still use both paths.
        self.assertEqual(routes,[u["supply_route"] for u in e.observation(g,"blue")["units"]])
        self.assertEqual(g["units"]["B"]["freight"]["received"],3)

    def test_shortest_depot_can_share_traffic_with_another(self):
        g = corridor()
        sc = g["scenario"]
        sc["logistics"]["capacity"].update(depot=7,crossing=100)
        sc["supply"]["blue"].append([0,0])
        g["units"]["C"]["q"] = 8
        net = supply.Network(g)
        net.deliver(g,activities=dict(B="march",C="march"))
        self.assertEqual([g["units"][i]["supply"] for i in "BC"],[100,100])
        sc["supply"]["range_ticks"] = 41
        supply.Network(g).deliver(g,activities=dict(B="march",C="march"))
        self.assertLess(g["units"]["B"]["supply"],100)

    def test_zero_stock_does_not_hide_an_open_route(self):
        g = corridor()
        for unit in g["units"].values():
            unit["supply"] = 1
        supply.Network(g).deliver(g,activities=dict(B="battle",C="battle"))
        self.assertEqual(g["units"]["B"]["supply"],0)
        self.assertTrue(g["units"]["B"]["in_supply"])
        self.assertTrue(any("stock at 0%" in m["message"] for m in g["events"]))

    def test_initial_rest_at_all_depots_and_friendly_visibility(self):
        g = e.new_game(e.load_scenario(ROOT/"scenarios/danube.json"))
        for side in e.SIDES:
            obs = e.observation(g,side)
            self.assertTrue(all("freight_estimate" not in c for c in obs["contacts"]))
            for u in obs["units"]:
                if e.regular(u):
                    estimate = u["freight_estimate"]
                    self.assertEqual(estimate["received"],estimate["used"])
                else:
                    self.assertNotIn("freight_estimate",u)
        resolve(g)
        self.assertTrue(all(u.get("supply",100)==100 for u in g["units"].values()))

    def test_single_division_uses_longer_route_around_weak_crossing(self):
        g = corridor()
        sc = g["scenario"]
        next(t for t in sc["tiles"] if e.pos(t)==(4,2))["terrain"] = "ford"
        sc["supply"]["limits"] = [dict(kind="crossing",at=[4,1],capacity=1)]
        g["units"]["C"]["strength"] = 0
        e.submit_orders(g,"blue",[dict(unit_id="B",type="march",target=[6,1])])
        supply.Network(g).deliver(g,activities=dict(B="march"))
        self.assertEqual(g["units"]["B"]["freight"]["received"],5)
        self.assertIn([4,2],e.observation(g,"blue")["units"][0]["supply_route"])
