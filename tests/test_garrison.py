import json
import unittest

from tests.test_danube import danube, e
from wargame.server import ROOT, Session


class GarrisonTests(unittest.TestCase):
    def setUp(self):
        self.g = e.new_game(danube())
        self.units = self.g["units"]
        self.units["A-Got"].update(q=3,r=9)
        self.net = e.supply.Network(self.g)
        self.ids = ["A-Lou","A-Got"]
        self.fighting = dict.fromkeys(self.ids,"battle")

    def test_shared_stores_and_no_preview_draw(self):
        g = self.g
        for _ in range(24):
            self.net.deliver(g,activities=self.fighting)
        self.assertTrue(0 < g["stores"]["3,9"] < 360)
        before = g["stores"].copy()
        for uid in self.ids:
            self.assertEqual(self.units[uid]["supply"],100)
        for side in e.SIDES:
            view = e.observation(g,side)
            self.assertNotIn("stores",view["scenario"])
            self.assertEqual(sum("local_stores" in u for u in view["units"]),2 if side=="red" else 0)
        self.assertEqual(before,g["stores"])
        session = Session(ROOT/"scenarios/danube.json")
        session.action("/api/load",dict(save=json.loads(json.dumps(g))))
        self.assertEqual(session.game["stores"],before)

    def test_isolation_and_exhaustion(self):
        g = self.g
        g["bridge_damage"] = {"3,10":10,"8,9":10,"12,8":10,"17,7":10,"22,6":10}
        g["stores"]["3,9"] = 1
        self.net.deliver(g,activities=self.fighting)
        self.assertEqual(g["stores"]["3,9"],0)
        for uid in self.ids:
            self.assertFalse(self.units[uid]["in_supply"])
            self.assertTrue(95.5 < self.units[uid]["supply"] < 100)
        g["turn"] = 3
        e.supply.check_relief(g)
        self.assertEqual(g["deliveries"],[False])
        self.net.deliver(g,activities=self.fighting)
        self.assertNotIn("local",self.units["A-Got"]["freight"])

    def test_capture_then_recapture(self):
        g = self.g
        for uid in self.ids:
            self.units[uid].update(q=3,r=10)
        self.units["F-Dup"].update(q=3,r=9)
        e.update_control(g)
        self.net.deliver(g)
        self.assertEqual(g["stores"]["3,9"],0)
        self.units["F-Dup"].update(q=3,r=8)
        self.units["A-Got"].update(q=3,r=9)
        e.update_control(g)
        self.net.deliver(g,activities=self.fighting)
        self.assertEqual(g["stores"]["3,9"],0)

    def test_infantry_and_horse_take_open_rear_route(self):
        self.units["F-Dup"].update(q=3,r=8)
        self.units["A-Got"].update(q=4,r=9)
        self.units["A-Fer"].update(q=3,r=9)
        for uid in ("A-Lou","A-Fer"):
            e.retreat(self.g,self.units[uid],(3,9))
            self.assertEqual(e.pos(self.units[uid]),(3,10))

    def test_bridge_safety(self):
        u = self.units["A-Lou"]
        self.g["bridge_damage"] = {"3,10":10}
        self.assertNotEqual(e.rally.fallback(self.g,u,(3,9)),(3,10))
        self.g["bridge_damage"] = {}
        self.units["F-Dup"].update(q=3,r=11)
        self.assertNotEqual(e.rally.fallback(self.g,u,(3,9)),(3,10))

    def test_automatic_breakoff_and_explicit_withdrawal(self):
        self.units["F-Dup"].update(q=3,r=8)
        u = self.units["A-Lou"]
        self.assertTrue(e.retreat(self.g,u,(3,9),forced=False))
        self.assertEqual(e.pos(u),(3,10))
        other = self.units["A-Got"]
        e.submit_orders(self.g,"red",[dict(unit_id="A-Got",type="withdraw",target=[4,9])])
        self.assertTrue(e.retreat(self.g,other,(3,9),forced=False))
        self.assertEqual(e.pos(other),(4,9))

    def test_old_save_does_not_gain_a_fresh_reserve(self):
        sc = danube()
        sc.pop("stores")
        old = e.new_game(sc)
        session = Session(ROOT/"scenarios/danube.json")
        session.action("/api/load",dict(save=old))
        self.assertNotIn("stores",session.game)
