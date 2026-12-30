import json
import unittest

from wargame import engine as e, campaign
from wargame.server import ROOT


def dated(start="1805-10-11T06:00"):
    sc = e.load_scenario(ROOT / "scenarios/crossroads.json")
    sc["start"] = start
    sc["units"] = [dict(u, parent=None, q=1, r=7) for u in sc["units"] if u["id"] == "B-D1"]
    sc["units"].append(dict(sc["units"][0], side="red", id="R-D1", q=16))
    return sc


def resolve(game):
    for side in e.SIDES:
        e.commit(game, side)
    e.resolve_turn(game)


class CampaignTests(unittest.TestCase):
    def test_clock_sight_and_night_schedule(self):
        g = e.new_game(dated())
        self.assertIn((3, 7), e.visibility(g, "blue"))
        resolve(g)
        obs = e.observation(g, "blue")
        self.assertEqual(obs["clock"], {"local":"1805-10-11T18:00", "night":True})
        self.assertNotIn((3, 7), e.visibility(g, "blue"))
        self.assertFalse(g["replay"]["blue"][-1]["clock"]["night"])
        order = dict(unit_id="B-D1", type="attack", target=[3, 7])
        self.assertEqual(e.preview_route(g, "blue", order)["minutes"], 360)
        with self.assertRaises(e.RuleError):
            e.submit_orders(g, "blue", [dict(order, attack_tick=11)])
        e.submit_orders(g, "blue", [dict(order, attack_tick=12)])
        resolve(g)
        frames = g["replay"]["blue"]
        self.assertEqual(frames[11]["units"][0]["q"], 2)
        self.assertEqual(frames[12]["units"][0]["q"], 3)
        self.assertEqual(frames[12]["units"][0]["fatigue"], 12)
        self.assertEqual(e.observation(g, "blue")["clock"]["local"], "1805-10-12T06:00")

    def test_preview_carries_partial_step_across_dawn(self):
        g = e.new_game(dated("1805-10-11T18:00"))
        g["units"]["B-D1"]["cooldown"] = 2
        order = dict(unit_id="B-D1", type="march", target=[6, 7])
        eta = e.preview_route(g, "blue", order)
        self.assertEqual(eta["end"], [4, 7])
        e.submit_orders(g, "blue", [order])
        resolve(g)
        self.assertEqual(g["units"]["B-D1"]["order"]["progress"], 2.5)
        resolve(g)
        reached = next(f for f in g["replay"]["blue"] if f["units"][0]["q"] == 6)
        self.assertEqual((24 + reached["tick"]) * 30, eta["minutes"])
        self.assertEqual(campaign.elapsed(g, 26), 38)
        self.assertEqual(campaign.elapsed(e.new_game(dated()), 26), 28)

    def test_entry_delays_privacy_save_and_replay(self):
        sc = dated()
        sc["units"].extend([dict(sc["units"][0], id="B-D2"),
                            dict(sc["units"][0], id="B-D3", arrival_turn=2)])
        g = e.new_game(sc)
        self.assertEqual(e.observation(g, "red")["arrivals"], [])
        self.assertNotIn("B-D3", json.dumps(e.observation(g, "red")))
        self.assertNotIn("B-D3", g["units"])
        with self.assertRaises(e.RuleError):
            e.submit_orders(g, "blue", [dict(type="hold", unit_id="B-D3")])
        resolve(g)
        self.assertNotIn("B-D3", g["units"])
        self.assertIn("delayed", g["events"][-1]["message"])
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        for game in (g, restored):
            e.submit_orders(game, "blue", [dict(type="march", unit_id="B-D1", target=[2,7])])
            resolve(game)
        self.assertEqual(restored, g)
        self.assertTrue(g["units"]["B-D3"]["in_supply"])
        self.assertEqual(g["units"]["B-D3"]["order"], e.hold())
        self.assertEqual(g["replay"]["blue"][-1]["arrivals"][0]["id"], "B-D3")
        self.assertEqual(e.observation(g, "blue")["arrivals"], [])

    def test_enemy_entry_block_and_invalid_dates(self):
        sc = dated()
        sc["units"].append(dict(sc["units"][0], id="later", q=16, arrival_turn=2))
        g = e.new_game(sc)
        resolve(g)
        self.assertNotIn("later", g["units"])
        for start in ("invalid", "1805-10-11T07:00", False):
            with self.assertRaises(e.RuleError):
                e.new_game(dict(sc, start=start))
        for turn in (0, 1, 99, True):
            sc["units"][-1]["arrival_turn"] = turn
            with self.assertRaises(e.RuleError):
                e.new_game(sc)
