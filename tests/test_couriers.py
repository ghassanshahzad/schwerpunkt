"""A marching division does not know its commander's new plan yet."""
import copy
import json
import unittest

from tests.command_trials import approach, march, resolve
from tests.test_depots import cut
from wargame import engine as e


def dusk():
    g = approach(False)
    g["scenario"].update(couriers=True,command_delay_ticks=3)
    return g


def redirect(g,q=6):
    e.submit_orders(g,"blue",[march("B-D1",q)])


def frame(g,tick):
    return next(u for u in g["replay"]["blue"][tick]["units"] if u["id"]=="B-D1")


class CourierTests(unittest.TestCase):
    def test_preview_and_arrival_use_actual_receipt_point(self):
        g = dusk()
        before = copy.deepcopy(g)
        result = e.preview_route(g,"blue",march("B-D1",6))
        self.assertEqual(g,before)
        self.assertEqual(result["movement"],[[8,0],[7,0],[6,0]])
        self.assertEqual(result["receipt"],[8,0])
        self.assertEqual(result["minutes"],450)
        redirect(g)
        self.assertTrue(e.validate_state(g))
        resolve(g)
        self.assertEqual(frame(g,2)["order"]["target"],[10,0])
        self.assertEqual(frame(g,2)["courier"]["order"]["command_wait"],1)
        self.assertEqual(frame(g,3)["order"]["target"],[6,0])
        self.assertEqual(frame(g,3)["q"],8)
        self.assertEqual(frame(g,14)["q"],7)
        self.assertEqual(frame(g,15)["q"],6)
        self.assertFalse(any("received march" in x["message"] for f in g["replay"]["red"] for x in f["events"]))

    def test_reroute_timing_sets_attack_floor(self):
        g = dusk()
        order = march("B-D1",6,"attack")
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[dict(order,attack_tick=14)])
        e.submit_orders(g,"blue",[dict(order,attack_tick=15)])
        self.assertEqual(g["units"]["B-D1"]["courier"]["order"]["attack_tick"],15)

    def test_revision_is_atomic_and_hold_cancels(self):
        g = dusk()
        redirect(g)
        before = copy.deepcopy(g)
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[march("B-D1",4),march("B-C",100)])
        self.assertEqual(g,before)
        redirect(g,5)
        unit = g["units"]["B-D1"]
        self.assertEqual(unit["courier"]["order"]["target"],[5,0])
        self.assertEqual(unit["order"]["progress"],2)
        e.submit_orders(g,"blue",[dict(unit_id="B-D1",type="hold")])
        self.assertNotIn("courier",unit)

    def test_enemy_contact_supersedes_instruction(self):
        g = dusk()
        g["units"]["R-D1"]["q"] = 8
        redirect(g)
        resolve(g)
        self.assertNotIn("courier",frame(g,2))
        self.assertTrue(any("replacement cancelled" in x["message"] for x in g["replay"]["blue"][2]["events"]))

    def test_blocked_old_route_changes_receipt(self):
        g = dusk()
        u = g["units"]["B-D1"]
        u.update(q=2,order=dict(type="march",path=[[3,0],[4,0]],target=[4,0],stance="balanced",progress=2))
        g["scenario"]["corps_range"] = 1
        cut(g)
        redirect(g,1)
        resolve(g)
        self.assertEqual(frame(g,3)["q"],2)
        self.assertEqual(frame(g,3)["order"]["path"],[[1,0]])

    def test_save_mid_delivery_and_reject_bad_routes(self):
        g = dusk()
        redirect(g)
        g["tick"] = 1
        e.resolve_movement(g)
        e.couriers.deliver(g)
        restored = json.loads(json.dumps(g))
        self.assertTrue(e.validate_state(restored))
        for key,value in (("path",[[8,0]]),("command_wait",0),("type","hold"),("forced","yes")):
            bad = copy.deepcopy(restored)
            bad["units"]["B-D1"]["courier"]["order"][key] = value
            with self.assertRaises(e.RuleError):
                e.validate_state(bad)
        for game in (restored,g):
            for i in (2,3):
                game["tick"] = i
                e.resolve_movement(game)
                e.couriers.deliver(game)
        self.assertEqual(restored,g)
        self.assertEqual(g["units"]["B-D1"]["order"]["path"],[[7,0],[6,0]])
