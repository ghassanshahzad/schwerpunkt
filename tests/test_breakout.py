import json
import unittest

from tests.test_engine import mini, order
from tests.test_campaign import resolve
from wargame import engine as e


def escape():
    g = mini()
    g["scenario"]["breakout"] = {"side":"red", "points":80, "exits":[{"q":4, "r":2, "name":"Road"}]}
    g["scenario"]["turn_hours"] = 3
    g["scenario"]["objectives"][0].update(q=4)
    g["units"]["R"]["strength"] = 75
    return g


class BreakoutTests(unittest.TestCase):
    def test_survivors_leave_once_keep_flag_and_stop_observing(self):
        g = escape()
        order(g, "red", "R", (4,2), "exit")
        resolve(g)
        self.assertNotIn("R", g["units"])
        self.assertFalse(e.visibility(g, "red"))
        self.assertEqual(e.occupancy(g).get((4,2), []), [])
        self.assertEqual(e.scores(g)["red"], dict(objectives=30, preservation=22.5, breakout=60, total=112.5))
        self.assertEqual(e.scores(g)["blue"]["breakout"], 20)
        self.assertEqual(g["replay"]["red"][4]["evacuation"]["saved"], 0)
        self.assertEqual(g["replay"]["red"][5]["evacuation"]["saved"], 75)
        self.assertEqual(e.observation(g, "red")["evacuation"]["departures"][0]["exit_tick"], 5)
        self.assertNotIn("evacuation", e.observation(g, "blue"))
        self.assertTrue(all("evacuation" not in f for f in g["replay"]["blue"]))
        self.assertNotIn("strength saved", str(e.observation(g, "blue")))
        self.assertNotIn("exit", e.observation(g, "blue")["rules"]["order_types"])
        self.assertIn("exit", e.observation(g, "red")["rules"]["order_types"])
        with self.assertRaises(e.RuleError):
            order(g, "red", "R", (4,2), "exit")
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        resolve(restored)
        self.assertEqual(e.scores(g), e.scores(restored))

    def test_march_stays_and_exit_on_site_pays_command_delay(self):
        g = escape()
        order(g, "red", "R", (4,2))
        resolve(g)
        self.assertIn("R", g["units"])
        g["units"]["R"]["parent"] = "absent"
        g["scenario"]["command_delay_ticks"] = 2
        data = dict(unit_id="R", type="exit", target=[4,2], path=[])
        self.assertEqual(e.preview_route(g, "red", data)["minutes"], 90)
        e.submit_orders(g, "red", [data])
        e.validate_state(g)
        resolve(g)
        self.assertEqual(g["escaped"]["R"]["exit_tick"], 3)

    def test_blocked_and_simultaneous_departure(self):
        for already in (False, True):
            g = escape()
            if already:
                g["units"]["R"]["q"] = 4
                g["units"]["B"]["q"] = 3
                order(g, "blue", "B", (4,2), "attack")
                g["units"]["B"]["order"]["progress"] = 4
            else:
                g["units"]["B"]["q"] = 4
            order(g, "red", "R", (4,2), "exit")
            resolve(g)
            self.assertIn("R", g["units"])
            self.assertTrue(e.engagement_of(g, "R"))
            self.assertEqual(e.scores(g)["blue"]["breakout"], 80)
            with self.assertRaises(e.RuleError):
                order(g, "red", "R", (4,2), "exit")

    def test_eligibility_and_bad_save(self):
        g = escape()
        with self.assertRaises(e.RuleError):
            order(g, "blue", "B", (4,2), "exit")
        with self.assertRaises(e.RuleError):
            order(g, "red", "R", (3,1), "exit")
        g["units"]["R"]["kind"] = "army"
        with self.assertRaises(e.RuleError):
            order(g, "red", "R", (4,2), "exit")
        g["units"]["R"]["kind"] = "infantry"
        order(g, "red", "R", (4,2), "exit")
        g["units"]["R"]["order"]["path"] = []
        with self.assertRaises(e.RuleError):
            e.validate_state(g)
        g["scenario"]["breakout"]["exits"][0]["q"] = 3
        with self.assertRaisesRegex(e.RuleError, "map edge"):
            e.validate_state(g)

    def test_final_exit_clears_reserve_and_sets_final_score(self):
        g = escape()
        g["scenario"]["max_turns"] = 1
        g["plans"]["red"]["reserve"] = "R"
        order(g, "red", "R", (4,2), "exit")
        resolve(g)
        self.assertEqual(g["result"]["red"]["breakout"], 60)
        self.assertIsNone(g["plans"]["red"]["reserve"])
        g["units"]["R"] = g["escaped"]["R"]
        with self.assertRaises(e.RuleError):
            e.validate_state(g)
