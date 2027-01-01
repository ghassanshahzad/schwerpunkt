"""The bridge and its northern town are distinct objectives for movement."""
import unittest

from tests.bridge_trials import SPAN, defence, french_orders, scenario
from tests.test_campaign import resolve
from wargame import engine as e


class CrossingRaceTests(unittest.TestCase):
    def opening(self, variant, plan):
        g = e.new_game(scenario(),1805)
        red = defence(g,variant)
        blue = french_orders(g,plan)
        for side,orders in (("blue",blue),("red",red)):
            e.submit_orders(g,side,orders)
        resolve(g)
        return g

    def test_forcing_the_road_and_span_costs_fatigue_without_time_gain(self):
        g = e.new_game(scenario(),1805)
        for kind in ("attack","reserve"):
            route = e.preview_route(g,"red",dict(unit_id="A-Fer",type=kind,target=list(SPAN),compare_pace=True))
            self.assertEqual(route["pace_limits"],["crossing","minimum"])
            self.assertEqual(route["minutes"],route["forced_estimate"]["minutes"])
            self.assertGreater(route["forced_estimate"]["fatigue"],route["fatigue"])
            if kind=="attack":
                arrival = route["minutes"]
        fatigue = []
        for variant in ("steady","line"):
            g = self.opening(variant,"race")
            self.assertEqual(g["control"]["17,6"],"blue")
            first = next(f for f in g["replay"]["red"] if any(u["id"]=="A-Fer" and e.pos(u)==SPAN
                                                               for u in f["units"]))
            self.assertEqual(first["tick"]*g["scenario"]["tick_minutes"],arrival)
            fatigue.append(g["units"]["A-Fer"]["fatigue"])
        self.assertGreater(fatigue[1],fatigue[0])

    def test_racing_for_the_span_can_deny_both_cavalry_formations(self):
        for variant in ("steady","line"):
            g = self.opening(variant,"span")
            for side,uid in (("red","A-Fer"),("blue","F-Kle")):
                self.assertFalse(any(u["id"]==uid and e.pos(u)==SPAN
                                     for f in g["replay"][side] for u in f["units"]))
            self.assertLess(g["units"]["A-Fer"]["cohesion"],80)

    def test_infantry_can_still_gain_time_on_approach(self):
        g = e.new_game(scenario(),1805)
        data = dict(unit_id="A-Kle",type="march",target=list(SPAN),compare_pace=True)
        route = e.preview_route(g,"red",data)
        self.assertNotIn("pace_limits",route)
        self.assertLess(route["forced_estimate"]["minutes"],route["minutes"])
        estimate = route["forced_estimate"]
        self.assertEqual(estimate["minutes"],g["scenario"]["turn_hours"]*60)
        clear = self.opening("foot","raid")
        self.assertEqual(e.pos(clear["units"]["A-Kle"]),SPAN)
        self.assertEqual(e.pos(clear["units"]["A-Fer"]),SPAN)
        for field in ("fatigue","straggling"):
            self.assertEqual(clear["units"]["A-Kle"][field],estimate[field])
        contested = self.opening("foot","span")
        self.assertNotEqual(e.pos(contested["units"]["A-Kle"]),SPAN)
