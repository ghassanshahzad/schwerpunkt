"""Separate the observation clock from the arrival clock."""
import copy
import json
import unittest

from tests.test_depots import road
from wargame import engine as e


def patrol():
    g = road(edition="napoleonic-v9")
    g["scenario"]["command_delay_ticks"] = 3
    blue = g["units"]["B-D1"]
    g["units"]["C"] = dict(copy.deepcopy(blue),id="C",name="Corps",kind="corps",q=0)
    blue["parent"] = "C"
    g["units"]["R-D1"].update(q=8,strength=94)
    return g


def observe(g,tick):
    g["tick"] = tick
    e.update_intelligence(g)
    return e.contact_reports(g,"blue")


class ScoutReportTests(unittest.TestCase):
    def test_private_until_arrival_then_frozen(self):
        g = patrol()
        self.assertEqual(observe(g,1),[])
        self.assertTrue(g["scout_mail"]["blue"])
        self.assertTrue(e.validate_state(g))
        view = e.observation(g,"blue")
        self.assertEqual(view["contacts"],[])
        self.assertNotIn("scout_mail",view)
        self.assertFalse(any("blue" in x["sides"] and x["kind"]=="intelligence" for x in g["events"]))
        saved = json.loads(json.dumps(g))
        for game in (g,saved):
            game["units"]["R-D1"].update(q=10,strength=12)
            self.assertFalse(observe(game,2))
            self.assertFalse(observe(game,3))
            c, = observe(game,4)
            self.assertEqual((c["q"],c["last_seen_tick"],c["received_tick"]),(8,1,4))
            self.assertEqual(c["age_minutes"],90)
            self.assertEqual(c["strength_range"],[75,100])
            self.assertNotIn("uid",c)
            self.assertFalse(observe(game,5)[0]["current"])
        self.assertEqual(g,saved)

    def test_newer_sighting_supersedes_old(self):
        g = patrol()
        observe(g,1)
        g["units"]["C"]["q"] = 4
        g["units"]["R-D1"]["q"] = 7
        c, = observe(g,2)
        self.assertEqual(c["report_minutes"],0)
        g["units"]["R-D1"]["q"] = 10
        c, = observe(g,4)
        self.assertEqual((c["q"],c["last_seen_tick"]),(7,2))
        self.assertFalse(c["current"])

    def test_recheck_before_arrival_suppresses_obsolete_position(self):
        g = patrol()
        observe(g,1)
        g["units"]["C"]["q"] = 4
        g["units"]["R-D1"]["q"] = 10
        self.assertFalse(observe(g,2))
        self.assertFalse(observe(g,4))

    def test_cavalry_screens_and_bypassing_observer(self):
        g = patrol()
        g["units"]["C"]["q"] = 4
        g["units"]["screen"] = dict(copy.deepcopy(g["units"]["R-D1"]),id="screen",kind="cavalry",q=7)
        self.assertEqual([c["q"] for c in observe(g,1)],[7])
        g["units"]["scout"] = dict(copy.deepcopy(g["units"]["B-D1"]),id="scout",kind="cavalry",parent=None,q=9)
        reports = observe(g,2)
        target, = [c for c in reports if c["q"]==8]
        self.assertEqual(target["strength_range"],[90,100])
        self.assertEqual(target["observation"],"close reconnaissance")

    def test_delivery_at_dawn_does_not_age_twice(self):
        g = patrol()
        observe(g,21)
        g["units"]["R-D1"]["q"] = 10
        c, = observe(g,24)
        g["turn"] += 1
        next_turn, = observe(g,0)
        self.assertEqual(c,next_turn)
        self.assertFalse(observe(g,1)[0]["current"])

    def test_invalid_mail_is_rejected(self):
        g = patrol()
        observe(g,1)
        for key,value in (("due",1),("uid","B-D1")):
            bad = copy.deepcopy(g)
            bad["scout_mail"]["blue"][0][key] = value
            with self.assertRaises(e.RuleError):
                e.validate_state(bad)
