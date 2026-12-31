import copy
import unittest

from tests.test_campaign import resolve
from tests.test_ulm import ulm
from wargame import engine as e


class MountedTests(unittest.TestCase):
    def test_road_advance_and_timing_are_unit_specific(self):
        sc = ulm()
        sc["column_ticks"] = 0  # Compare both arms on a clear road.
        g = e.new_game(sc)
        mounted = dict(unit_id="A-Fer",type="attack",target=[8,4])
        infantry = dict(mounted,unit_id="A-Got")
        self.assertEqual(e.preview_route(g,"red",mounted)["minutes"],240)
        self.assertEqual(e.preview_route(g,"red",infantry)["minutes"],360)
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"red",[dict(mounted,attack_tick=7)])
        e.submit_orders(g,"red",[dict(mounted,attack_tick=8),dict(infantry,attack_tick=12)])
        obs = e.observation(g,"red")
        ticks = {u["id"]: u.get("step_ticks") for u in obs["units"]}
        self.assertEqual((ticks["A-Fer"],ticks["A-Got"]),(2,3))
        resolve(g)
        def arrival(uid):
            return next(f["tick"] for f in g["replay"]["red"]
                        if any(u["id"] == uid and e.pos(u) == (8,4) for u in f["units"]))
        self.assertEqual((arrival("A-Fer"),arrival("A-Got")),(8,12))

    def test_night_roads_do_not_change_crossings_or_supply(self):
        sc = ulm()
        sc["start"]="1805-10-11T18:00"
        g = e.new_game(sc)
        g["units"]["A-Fer"].update(q=10,r=9)
        crossing = dict(unit_id="A-Fer",type="march",target=[10,10])
        road = dict(crossing,target=[9,9])
        plain = copy.deepcopy(g)
        plain["scenario"]["travel"]["minutes_per_km"]["mounted"] = 22.5
        self.assertEqual(e.preview_route(g,"red",crossing)["minutes"],240)
        self.assertEqual(e.preview_route(g,"red",road)["minutes"],120)
        self.assertEqual(e.preview_route(plain,"red",road)["minutes"],180)
        self.assertEqual(e.supply.Network(g).edges,e.supply.Network(plain).edges)
        sc["cavalry_road_ticks"] = 0
        with self.assertRaises(e.RuleError):
            e.new_game(sc)
