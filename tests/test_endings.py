import copy
import json
import unittest

from tests.test_campaign import resolve
from tests.test_ulm import ulm
from tests.test_breakout import escape
from tests.test_engine import order
from wargame import engine as e, endings
from wargame.server import Session, ROOT


class EndingsTests(unittest.TestCase):
    def test_last_departure_needs_no_unopposed_mop_up(self):
        game = escape()
        game["scenario"]["early_end"] = True
        order(game, "red", "R", (4,2), "exit")
        resolve(game)
        self.assertEqual(game["phase"], "ended")
        self.assertEqual(game["outcome"], dict(reason="field_clear",winner="red"))
        self.assertEqual(game["turn"], 1)
        self.assertEqual(game["result"]["red"]["objectives"], 30)
        self.assertNotIn("outcome", game["replay"]["blue"][0])
        self.assertTrue(e.validate_state(json.loads(json.dumps(game))))

    def test_repeatable_definitive_results_in_both_directions(self):
        for winner in e.SIDES:
            g = e.new_game(ulm())
            if winner == "blue":
                for u in g["units"].values():
                    if u["side"] == "red" and e.regular(u):
                        u["strength"] = 10
            else:
                g["tick"] = 1
                for u in list(g["units"].values()):
                    if u["side"] == "red" and e.regular(u) and u["id"] != "A-Fer":
                        u.update(q=8, r=0)
                        e.breakout.depart(g,u)
                g["tick"] = 0
            self.assertTrue(endings.field_force(g, "red"))
            self.assertEqual(endings.reason(g), "decisive")
            resolve(g)
            self.assertEqual(g["outcome"],dict(reason="decisive",winner=winner))

    def test_future_tie_and_pending_reinforcement_keep_turn_open(self):
        g = escape()
        g["scenario"]["early_end"] = True
        g["units"]["R"]["strength"] = 50
        g["scenario"]["objectives"][0]["points"] = 15
        # 40 + 15 preservation + 15 flags vs 40 guaranteed, still open.
        self.assertIsNone(endings.reason(g))
        g["units"]["R"]["strength"] = 40
        g["scenario"]["objectives"][0]["points"] = 4
        low, high = endings.bounds(g)["red"]
        self.assertEqual(high,endings.bounds(g)["blue"][0])
        self.assertIsNone(endings.reason(g))
        g["units"]["R"]["strength"] = 39
        self.assertEqual(endings.reason(g),"decisive")
        g["reinforcements"] = {"late":dict(g["units"]["R"], id="late", arrival_turn=2, strength=100)}
        g["units"]["R"]["strength"] = 0
        self.assertIsNone(endings.reason(g))

    def test_concession_is_explicit_and_does_not_resolve(self):
        s = Session(ROOT/"scenarios/veyr.json")
        s.action("/api/commit", {"side":"red"})
        original = copy.deepcopy(s.game)
        for packet in ({"side":"blue"}, {"turn":1}, {"side":"red","turn":1}, {"side":"blue","turn":2}):
            with self.assertRaises(e.RuleError):
                s.action("/api/concede",packet)
            self.assertEqual(s.game,original)
        view = s.action("/api/concede", {"side":"blue","turn":1})
        self.assertEqual(view["outcome"],dict(reason="concession",winner="red"))
        self.assertEqual(s.game["units"],original["units"])
        self.assertTrue(e.validate_state(s.game))
        with self.assertRaises(e.RuleError):
            endings.concede(s.game,"red")

    def test_concession_on_delivery_date_leaves_no_fictitious_receipt(self):
        s = Session(ROOT/"scenarios/veyr.json")
        resolve(s.game)
        endings.concede(s.game,"red")
        self.assertEqual(s.game["deliveries"],[])
        s.action("/api/load", {"save":json.loads(json.dumps(s.game))})
        self.assertEqual(e.observation(s.game,"red")["outcome"]["winner"],"blue")
