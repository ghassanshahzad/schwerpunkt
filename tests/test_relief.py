"""Relief deadlines are based on actual delivery and physical presence."""
import json
import unittest

from wargame import engine as e, operations
from wargame.server import ROOT, Session


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.session = Session(ROOT / "scenarios/veyr.json")
        self.g = self.session.game

    def resolve(self):
        for side in e.SIDES:
            e.commit(self.g, side)
        e.resolve_turn(self.g)

    def test_garrison_is_cut_off_and_only_receivers_get_reports(self):
        g = self.g
        self.assertFalse(g["units"]["B-D5"]["in_supply"])
        self.assertTrue(g["units"]["B-D1"]["in_supply"])
        self.resolve()
        self.assertEqual(g["deliveries"], [])
        self.resolve()
        self.assertEqual(g["deliveries"], [False])
        self.assertEqual(g["replay"]["blue"][-2]["deliveries"], [])
        self.assertEqual(g["replay"]["blue"][-1]["deliveries"], [False])
        self.assertNotIn("deliveries", e.observation(g, "red"))
        self.assertNotIn("deliveries", g["replay"]["red"][-1])
        self.assertEqual(e.scores(g)["red"]["relief"], 10)
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        self.assertEqual(restored, g)

    def test_reopening_line_can_score_the_next_train(self):
        g = self.g
        self.resolve()
        self.resolve()
        for u in g["units"].values():
            if u["side"] == "red":
                u["strength"] = 0
        for _ in range(4):
            self.resolve()
        self.assertEqual(g["deliveries"], [False, True, True])
        self.assertEqual(g["result"]["blue"]["relief"], 20)
        self.assertEqual(g["result"]["red"]["relief"], 10)
        self.assertEqual(e.observation(g, "red")["deliveries"], g["deliveries"])
        for row in g["result"].values():
            self.assertEqual(row["total"], round(row["objectives"]+row["preservation"]+row["relief"],1))

    def test_a_flag_or_hq_alone_cannot_receive_supplies(self):
        g = self.g
        for unit in g["units"].values():
            if unit["side"] == "red" or unit["id"] in ("B-D5","B-D6"):
                unit["strength"] = 0
        self.resolve()
        self.resolve()
        self.assertEqual(g["control"]["12,6"], "blue")
        self.assertEqual(g["deliveries"], [False])

    def test_corridor_planner_uses_sightings_and_keeps_the_garrison(self):
        g = self.g
        view = e.observation(g, "blue")
        gap = operations.corridor_gap(g, view, g["scenario"]["relief"])
        self.assertIsNotNone(gap)
        orders = e.local_orders(g, "blue")
        self.assertTrue(any(o.get("target") == list(gap) for o in orders))
        self.assertTrue(all(o["type"] in ("hold", "defend") for o in orders
                            if o["unit_id"] in ("B-D5","B-D6")))
        g["units"]["R-D3"].update(q=14, r=10)
        self.assertEqual(operations.corridor_gap(g, view, g["scenario"]["relief"]), gap)

    def test_reject_invalid_schedules_and_changed_receipt_count(self):
        for key, value in (("turns",[1,1]), ("turns",[0]), ("turns",[7]), ("target",[0,0]),
                           ("points",-1), ("side","other")):
            config = self.session.scenario
            with self.assertRaises(e.RuleError):
                e.new_game(dict(config, relief={**config["relief"], key:value}))
        self.g["deliveries"] = [True]
        with self.assertRaises(e.RuleError):
            e.validate_state(self.g)
