import unittest

from tests.test_ulm import ulm
from tests.test_campaign import resolve
from wargame import engine as e, endings, supply
from wargame.server import Session


class TrainTests(unittest.TestCase):
    def test_train_needs_live_supply_and_an_organised_garrison(self):
        for change in ({}, dict(in_supply=False), dict(condition="routed"), dict(q=7)):
            g = e.new_game(ulm())
            g["units"]["A-Lou"].update(change)
            self.assertEqual(g["control"]["8,9"], "red")
            supply.check_relief(g)
            self.assertEqual(g["deliveries"], [not change])
            scores = e.scores(g)
            self.assertEqual(scores["blue"]["relief"], 13 if change else 0)
            self.assertEqual(scores["red"]["relief"], 0 if change else 13)

    def test_observations_replay_and_score_ceiling(self):
        g = e.new_game(ulm())
        initial = endings.bounds(g)
        resolve(g)
        self.assertEqual(e.observation(g, "red")["deliveries"], [True])
        self.assertNotIn("deliveries", e.observation(g, "blue"))
        self.assertEqual(g["replay"]["red"][-2]["deliveries"], [])
        self.assertEqual(g["replay"]["red"][-1]["deliveries"], [True])
        self.assertNotIn("deliveries", g["replay"]["blue"][-1])
        self.assertEqual(endings.bounds(g)["red"][0], initial["red"][0] + 13)
        self.assertEqual(endings.bounds(g)["blue"][1], initial["blue"][1] - 13)

    def test_saved_campaign_without_trains_keeps_original_rules(self):
        session = Session()
        session.action("/api/reset", dict(scenario="ulm"))
        recent = session.game
        old = ulm()
        old.pop("relief")
        old["sides"]["red"]["brief"] = "Old evacuation orders"
        g = e.new_game(old)
        resolve(g)
        obs = session.action("/api/load", dict(save=g,side="red"))
        self.assertNotIn("deliveries", obs)
        self.assertNotIn("relief", obs["scenario"])
        self.assertIn("deliveries", session.action("/api/load", dict(save=recent, side="red")))

    def test_forward_pressure_and_depth_issue_different_first_orders(self):
        calls = {}
        for style in ("forward","depth"):
            g = e.new_game(ulm(), doctrines={"blue":style})
            calls[style] = [o["unit_id"] for o in e.local_orders(g, "blue")
                            if o.get("target") == [8,9] and o["type"] == "attack"]
        self.assertGreaterEqual(len(calls["forward"]), 2)
        self.assertNotEqual(calls["forward"], calls["depth"])
