import json
import unittest

from tests.test_campaign import dated, resolve
from wargame import engine as e
from wargame.server import ROOT, Session


def march_game(scale, mounted=False, dark=False):
    sc = dated("1805-10-11T18:00" if dark else "1805-10-11T06:00")
    sc.update(ruleset="napoleonic-v2",hex_km=scale)
    sc["units"][0].update(kind="cavalry" if mounted else "infantry",fatigue=0)
    sc["roads"] = [[[x,7],[x+1,7]] for x in range(1,15)]
    return e.new_game(sc)


class ScaleTests(unittest.TestCase):
    def run_route(self, scale, length, mounted=False, forced=False, dark=False):
        g = march_game(scale,mounted,dark)
        order = dict(unit_id="B-D1",type="march",target=[1+length,7],forced=forced)
        preview = e.preview_route(g,"blue",order)
        e.submit_orders(g,"blue",[order])
        for turns in range(4):
            resolve(g)
            if not turns:
                self.assertEqual(preview["end"],list(e.pos(g["units"]["B-D1"])))
            for frame in g["replay"]["blue"]:
                u = frame["units"][0]
                if u["q"] == 1+length:
                    self.assertEqual(preview["minutes"],(turns*24+frame["tick"])*30)
                    self.assertEqual(preview["fatigue"],u["fatigue"])
                    return preview["minutes"], u["cohesion"]
            g = json.loads(json.dumps(g))
            e.validate_state(g)
        self.fail("March did not finish")

    def test_twelve_km_foot_horse_forcing_night(self):
        for km in [4,6]:
            steps = 12//km
            self.assertEqual(self.run_route(km,steps), (270,98.2))
            self.assertEqual(self.run_route(km,steps,mounted=True)[0],180)
            self.assertEqual(self.run_route(km,steps,forced=True)[0],180)
            self.assertEqual(self.run_route(km,steps,dark=True)[0],540)

    def test_light_transition_partial_hex_and_save(self):
        self.assertEqual(self.run_route(6,6)[0],900)
        self.assertEqual(self.run_route(5,5,dark=True)[0],930)
        self.assertEqual(self.run_route(6,5,dark=True)[0],1050)

    def test_road_carry_and_attack_deadline(self):
        g = march_game(6)
        order = dict(unit_id="B-D1",type="attack",target=[3,7])
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[dict(order,attack_tick=8)])
        e.submit_orders(g,"blue",[dict(order,attack_tick=9)])
        resolve(g)
        self.assertEqual(g["replay"]["blue"][5]["units"][0]["order"]["progress"],.5)

    def test_old_edition_retains_original_speed(self):
        session = Session(scenario=ROOT/"scenarios/danube.json")
        old = json.loads(json.dumps(session.game))
        old["scenario"].pop("travel")
        old["scenario"].pop("logistics")
        old["scenario"].pop("crossing_guard")
        old["scenario"].pop("reserve_ticks")
        old["scenario"].pop("field_depot")
        old["scenario"].pop("road_use")
        old["scenario"].pop("couriers")
        old["scenario"].pop("scout_reports")
        old.pop("scout_mail")
        old.pop("depots")
        old["scenario"]["ruleset"] = "napoleonic-v1"
        self.assertEqual(e.road_ticks(session.game,None),4.5)
        session.action("/api/load",dict(side="blue",save=old))
        self.assertEqual(e.road_ticks(session.game,None),3)

    def test_bad_scale_and_invalid_profile(self):
        for scale in (0,-1,False,float('inf'),1):
            with self.assertRaises(e.RuleError):
                march_game(scale)
