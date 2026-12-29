"""Approach drafts must be legal, optional and blind to hidden forces."""
import copy
import unittest

from wargame import engine as e
from wargame.server import ROOT, Session


class ApproachTests(unittest.TestCase):
    def setUp(self):
        self.session = Session(ROOT / "scenarios/long-hook.json", seed=17)
        self.request = dict(side="blue", units=["B-D1", "B-D2"], target=[6, 7])

    def draft(self, **overrides):
        return self.session.action("/api/approaches", dict(self.request, **overrides))

    def test_pair_is_read_only_and_arrives_from_two_sides(self):
        s = self.session
        saved = copy.deepcopy(s.game)
        plan = self.draft()
        self.assertEqual(saved, s.game)
        orders = [row["order"] for row in plan["proposals"]]
        self.assertEqual({o["attack_tick"] for o in orders}, {21})
        self.assertEqual(e.distance(*(o["path"][-2] for o in orders)), 2)
        self.assertTrue(any(row["control_minutes"] for row in plan["proposals"]))
        s.action("/api/import", {"side":"blue", "packet": dict(side="blue", turn=1, orders=orders)})
        for side in e.SIDES:
            s.action("/api/commit", {"side":side})
        frame = s.game["replay"]["blue"][21]
        report = next(evt for evt in frame["events"] if evt["kind"] == "battle")
        self.assertEqual(len(report["details"]), 2)
        self.assertTrue(all("flanking" in row["factors"] for row in report["details"]))

    def test_staging_and_corps_reserves(self):
        s = self.session
        s.action("/api/order", {"order":dict(unit_id="B-D2", type="defend")})
        plan = s.action("/api/corps-plan", dict(side="blue", hq="B-C1", mission="stage", target=[6,7]))
        orders = [row["order"] for row in plan["proposals"]]
        self.assertEqual(len(orders), 2)
        for order in orders:
            self.assertNotEqual(order["unit_id"], "B-D2")
            self.assertEqual(order["type"], "march")
            self.assertEqual(e.distance(order["target"], (6,7)), 1)
            self.assertNotIn([6,7], order["path"])
        e.submit_orders(s.game, "blue", orders)

    def test_hidden_enemy_movement_does_not_change_routes(self):
        g = self.session.game
        initial = self.draft()
        g["units"]["R-K"].update(q=17, r=10)
        e.update_intelligence(g)
        self.assertEqual(self.draft(), initial)

    def test_impossible_timing_and_bad_units(self):
        for ids in (["B-D1","B-D1"], ["B-D1","R-D1"], ["B-A","B-D2"]):
            with self.assertRaises(e.RuleError):
                self.draft(units=ids)
        self.session.game["scenario"]["turn_hours"] = 1
        with self.assertRaisesRegex(e.RuleError, "Stage first"):
            self.draft()
        self.assertEqual(len(self.draft(stage=True)["proposals"]), 2)
