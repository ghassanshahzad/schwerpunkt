import copy
import json
import unittest

from tests.test_breakout import escape
from tests.test_campaign import resolve
from tests.test_engine import order
from wargame import engine as e
from wargame.server import ROOT, Session


def ulm():
    return e.load_scenario(ROOT / "scenarios" / "ulm.json")


class PassageTests(unittest.TestCase):
    def test_one_column_at_a_time_and_save(self):
        g = escape()
        g["scenario"]["breakout"]["passage_ticks"] = 4
        g["units"]["S"] = copy.deepcopy(dict(g["units"]["R"], id="S"))
        for uid in ("S", "R"):
            order(g, "red", uid, (4,2), "exit")
        resolve(g)
        self.assertEqual(g["units"]["R"]["order"]["passage"], 1)
        self.assertNotIn("passage", g["units"]["S"]["order"])
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        resolve(g)
        resolve(restored)
        self.assertEqual(g, restored)
        self.assertEqual(g["escaped"]["R"]["exit_tick"], 3)
        self.assertEqual(g["units"]["S"]["order"]["passage"], 3)
        resolve(g)
        self.assertEqual(g["escaped"]["S"]["exit_tick"], 1)
        self.assertEqual(g["phase"], "planning")  # The opposing army still needs the flag.
        order(g, "blue", "B", (4,2))
        for _ in range(3):
            resolve(g)
        self.assertEqual(g["phase"], "ended")
        self.assertLess(g["turn"], g["scenario"]["max_turns"])

    def test_contact_pauses_passage_and_cancel_discards_work(self):
        g = escape()
        g["scenario"]["breakout"]["passage_ticks"] = 4
        order(g, "red", "R", (4,2), "exit")
        resolve(g)
        g["units"]["B"]["q"] = 3
        order(g, "blue", "B", (4,2), "attack")
        g["units"]["B"]["order"]["progress"] = 4
        resolve(g)
        self.assertEqual(g["units"]["R"]["order"]["passage"], 1)
        e.submit_orders(g, "red", [dict(unit_id="R", type="hold")])
        self.assertNotIn("passage", g["units"]["R"]["order"])

    def test_invalid_delay_and_passage(self):
        g = escape()
        g["scenario"]["breakout"]["passage_ticks"] = -1
        with self.assertRaises(e.RuleError):
            e.validate_state(g)
        g["scenario"]["breakout"]["passage_ticks"] = 4
        order(g, "red", "R", (4,2), "exit")
        g["units"]["R"]["order"]["passage"] = 2
        with self.assertRaises(e.RuleError):
            e.validate_state(g)


class UlmTests(unittest.TestCase):
    def test_map_connections_and_calendar(self):
        g = e.new_game(ulm())
        self.assertEqual(e.observation(g, "blue")["clock"]["local"], "1805-10-11T06:00")
        tiles, roads = e.maps(g)
        self.assertEqual(len(tiles), g["scenario"]["width"] * g["scenario"]["height"])
        for edge in roads:
            self.assertTrue(e.edge_cost(tiles, roads, *edge))
        for s in e.SIDES:
            obs = e.observation(g, s)
            self.assertTrue(all(u["side"] == s for u in obs["units"]))
            for u in obs["units"]:
                for road in obs["scenario"]["breakout"]["exits"]:
                    e.pathfind(g, e.pos(u), e.pos(road))
        self.assertEqual(set(g["control"].values()), set(e.SIDES))
        self.assertNotIn("F-Bar", str(e.observation(g, "red")))

    def test_road_screen_and_breakout_use_only_friendly_reports(self):
        g = e.new_game(ulm(), doctrines={"blue":"depth","red":"depth"})
        stops = {e.pos(r) for r in g["scenario"]["breakout"]["exits"]}
        for side in e.SIDES:
            orders = e.local_orders(g, side)
            roads = {tuple(o["target"]) for o in orders if o.get("target")}
            self.assertTrue(stops <= roads)
            if side == "red":
                self.assertTrue(any(o["type"] == "exit" for o in orders))
                self.assertTrue(any(o["type"] in ("demolish", "defend") for o in orders))
            clone = copy.deepcopy(g)
            visible = e.visibility(g, side)
            unseen = [u for u in clone["units"].values() if u["side"] != side and e.pos(u) not in visible]
            self.assertTrue(unseen)
            for i, u in enumerate(unseen):
                u.update(q=i, r=0)
            e.update_intelligence(clone, report=False)
            self.assertEqual(e.observation(g, side), e.observation(clone, side))
            self.assertEqual(orders, e.local_orders(clone, side))
            e.submit_orders(g, side, orders)
        resolve(g)
        self.assertEqual(g["turn"], 2)
        self.assertIn("F-Bar", g["units"])
        self.assertTrue(e.validate_state(g))

    def test_playable_from_menu_with_side_filtered_save_and_resume(self):
        session = Session(seed=1805)
        obs = session.action("/api/reset", {"scenario":"ulm", "side":"red"})
        self.assertEqual(obs["evacuation"]["saved"], 0)
        session.action("/api/order", dict(side="red",order=dict(unit_id="A-Hoh",type="exit",target=[8,0])))
        for turn in range(2):
            for side in e.SIDES:
                session.action("/api/commit", {"side":side})
            snapshot = json.loads(json.dumps(session.game))
            session.action("/api/load", dict(side="red",save=snapshot))
        self.assertGreater(e.observation(session.game, "red")["evacuation"]["saved"], 0)
        self.assertNotIn("evacuation", e.observation(session.game, "blue"))
