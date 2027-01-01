"""Small, deterministic river cases. No scenario names in the rule."""
import json
import random
import unittest

from tests.test_engine import mini, order
from tests.test_campaign import resolve
from wargame import engine as e
from wargame.server import ROOT, Session


def crossing():
    g = mini()
    sc = g["scenario"]
    sc["crossing_guard"] = dict(minutes=120,cohesion=40,fatigue=75)
    sc["turn_hours"] = 3
    for tile in sc["tiles"]:
        if e.pos(tile)==(2,2):
            tile["terrain"] = "ford"
    e.submit_orders(g,"red",[dict(unit_id="R",type="defend")])
    order(g,"blue","B",(2,2))
    return g


def ready(g):
    g["units"]["R"]["order"]["prepared_minutes"] = 120
    g["units"]["B"]["order"]["progress"] = 5


class GuardTests(unittest.TestCase):
    def test_unoccupied_ford_contested_from_bank(self):
        g = crossing()
        resolve(g)
        u = g["units"]["R"]
        self.assertEqual(e.pos(u),(3,2))
        self.assertEqual(e.pos(g["units"]["B"]),(1,2))
        self.assertEqual(e.engagement_of(g,"R")["guard"],"R")
        self.assertLess(u["strength"],100)
        self.assertNotIn("2,2",g["control"])
        self.assertTrue(e.validate_state(json.loads(json.dumps(g))))
        view = e.observation(g,"red")
        self.assertEqual(view["units"][0]["guard"]["status"],"Contesting crossing")
        self.assertNotIn("prepared defence",view["battles"][-1]["details"][0]["factors"])
        self.assertFalse(any("guard" in c for c in e.observation(g,"blue")["contacts"]))
        self.assertTrue(any("contested" in ev["message"] for ev in g["replay"]["red"][-1]["events"]))

    def test_ineligible_banks_do_not_block(self):
        for changes in [dict(kind="cavalry"),dict(cohesion=39),dict(fatigue=76),
                        dict(order=e.hold()),dict(cooldown=1)]:
            g = crossing()
            ready(g)
            g["units"]["R"].update(changes)
            e.resolve_movement(g)
            self.assertEqual(e.pos(g["units"]["B"]),(2,2))
        for mode in ("early","legacy","ordinary"):
            g = crossing()
            ready(g)
            if mode=="early":
                g["units"]["R"]["order"]["prepared_minutes"] = 90
            if mode=="legacy":
                del g["scenario"]["crossing_guard"]
            if mode=="ordinary":
                for tile in g["scenario"]["tiles"]:
                    tile["terrain"] = "plain"
            e.resolve_movement(g)
            self.assertEqual(e.pos(g["units"]["B"]),(2,2))

    def test_direct_assault_pins_or_recalls_guard(self):
        for simultaneous in (True,False):
            g = crossing()
            ready(g)
            if not simultaneous:
                e.resolve_movement(g)
                self.assertTrue(e.engagement_of(g,"R"))
            other = dict(g["units"]["B"],id="C",q=3,r=1,order=e.hold())
            g["units"]["C"] = other
            order(g,"blue","C",(3,2),"attack")
            other["order"]["progress"] = 4
            e.resolve_movement(g)
            self.assertEqual(e.engagement_of(g,"R")["hex"],[3,2])
            self.assertEqual(len(g["engagements"]),1)
            self.assertIsNone(e.engagement_of(g,"B"))
            e.resolve_movement(g)
            self.assertEqual(e.pos(g["units"]["B"]),(2,2))
            self.assertTrue(e.validate_state(g))

    def test_one_guard_cannot_cover_two_simultaneous_arrivals(self):
        g = crossing()
        ready(g)
        next(t for t in g["scenario"]["tiles"] if e.pos(t)==(3,1))["terrain"]="ford"
        g["units"]["C"] = dict(g["units"]["B"],id="C",q=3,r=0,order=e.hold())
        order(g,"blue","C",(3,1))
        g["units"]["C"]["order"]["progress"] = 5
        e.resolve_movement(g)
        self.assertEqual(len(g["engagements"]),1)
        self.assertEqual(e.pos(g["units"]["C"]),(3,1))
        self.assertTrue(e.validate_state(g))

    def test_garrison_on_crossing_fights_alone(self):
        g = crossing()
        ready(g)
        g["units"]["S"] = dict(g["units"]["R"],id="S",q=2,order=e.hold())
        e.resolve_movement(g)
        self.assertIsNone(e.engagement_of(g,"R"))
        self.assertEqual(e.engagement_of(g,"S")["members"]["red"],["S"])

    def test_guard_may_be_forced_back(self):
        g = crossing()
        ready(g)
        e.resolve_movement(g)
        g["units"]["R"]["cohesion"] = 20
        e.resolve_combat(g,random.Random(7))
        self.assertIsNone(e.engagement_of(g,"R"))
        self.assertEqual(g["units"]["R"]["order"],e.hold())
        e.resolve_movement(g)
        self.assertEqual(e.pos(g["units"]["B"]),(2,2))

    def test_earlier_rules_and_invalid_settings(self):
        session = Session(ROOT/"scenarios/danube.json")
        g = json.loads(json.dumps(session.game))
        for n in (0,121,True,270):
            g["scenario"]["crossing_guard"]["minutes"] = n
            with self.assertRaises(e.RuleError):
                e.validate_state(g)
        sc = json.loads((ROOT/"scenarios/danube.json").read_text())
        old = e.new_game(dict(sc,ruleset="napoleonic-v3"))
        view = session.action("/api/load",dict(save=old))
        self.assertNotIn("crossing_guard",view["scenario"])
