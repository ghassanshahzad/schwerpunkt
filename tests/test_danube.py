import json
import unittest

from tests.test_campaign import resolve
from wargame import engine as e
from wargame.server import Session, ROOT


def danube():
    return e.load_scenario(ROOT / "scenarios" / "danube.json")


class DanubeTests(unittest.TestCase):
    def test_both_banks_and_every_crossing(self):
        g = e.new_game(danube())
        tiles, roads = e.maps(g)
        self.assertEqual(len(tiles), 25*19)
        for edge in roads:
            self.assertIsNotNone(e.edge_cost(tiles, roads, *edge))
        crossings = {e.pos(b) for b in e.bridges.sites(g)}
        self.assertEqual(len(crossings),5)
        with self.assertRaises(e.RuleError):
            e.pathfind(g,(8,4),(21,16),avoid=crossings)
        for p in crossings:
            self.assertIn(list(p), e.pathfind(g,(8,4),(21,16),avoid=crossings-{p}))
        for side in e.SIDES:
            obs = e.observation(g, side)
            self.assertNotIn("breakout", obs["scenario"])
            self.assertTrue(all(u["side"] == side for u in obs["units"]))
            self.assertTrue(all(u.get("in_supply",True) for u in obs["units"]))

    def test_station_moves_and_saved_game_resumes_before_deadline(self):
        session = Session(seed=1805)
        session.action("/api/reset",dict(scenario="danube",side="red"))
        for _ in range(5):
            resolve(session.game)
        g = session.game
        self.assertEqual(g["deliveries"],[True, True])
        self.assertEqual(e.supply.next_mission(g["scenario"]["relief"],6)["target"],[14,13])
        e.submit_orders(g,"red",[dict(type="march",unit_id="A-Kle",target=[14,14])])
        resolve(g)
        snapshot = json.loads(json.dumps(g))
        session.action("/api/load",dict(side="red",save=snapshot))
        for game in (g,session.game):
            resolve(game)
            self.assertEqual(game["deliveries"],[True,True,False])
            self.assertNotIn("deliveries", e.observation(game,"blue"))
            self.assertEqual(e.scores(game)["blue"]["relief"],10)
        self.assertEqual(g,session.game)

    def test_invalid_schedule(self):
        for posts in ([], [[3,9]] * 5, [[3,9]] * 5 + [[17,7]], [[14,13]] * 6):
            sc = danube()
            sc["relief"]["posts"] = posts
            with self.assertRaises(e.RuleError):
                e.new_game(sc)
