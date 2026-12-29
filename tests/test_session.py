import copy
import json
import unittest
from wargame.server import Session
from wargame.engine import RuleError

class SessionTests(unittest.TestCase):
    def test_new_game_catalogue_and_safe_switch(self):
        s = Session(seed=17, doctrine="depth")
        games = s.action("/api/scenarios", {})
        self.assertTrue({"veyr","long-hook","crossroads"} <= {sc["id"] for sc in games})
        self.assertTrue(all("units" not in sc for sc in games))
        first = s.game
        with self.assertRaises(RuleError):
            s.action("/api/reset", {"scenario":"../veyr.json"})
        self.assertIs(first, s.game)
        new = s.action("/api/reset", {"scenario":"veyr","side":"red"})
        self.assertEqual(new["side"], "red")
        self.assertEqual(new["scenario"]["id"], "veyr")
        self.assertEqual(s.game["plans"]["blue"]["doctrine"], "depth")
        self.assertEqual(s.action("/api/reset", {})["scenario"]["id"], "veyr")
        with self.assertRaises(RuleError):
            s.action("/api/load", {"save": first})

    def test_both_commit_advances(self):
        s=Session();s.action("/api/commit",{"side":"blue"})
        self.assertEqual(s.game["turn"],1)
        obs=s.action("/api/commit",{"side":"red"})
        self.assertEqual(obs["turn"],2);self.assertEqual(obs["side"],"red")
    def test_import_and_local_opponent(self):
        s=Session()
        obs=s.action("/api/import",{"side":"blue","packet":{"version":1,"side":"blue","turn":1,"orders":[{"unit_id":"B-D1","type":"march","target":[6,3]}]}})
        self.assertEqual(next(u for u in obs["units"] if u["id"]=="B-D1")["order"]["target"],[6,3])
        obs=s.action("/api/local-opponent",{"side":"blue"});self.assertEqual(obs["turn"],2)
    def test_invalid_does_not_mutate(self):
        s=Session();before=copy.deepcopy(s.game)
        with self.assertRaises(RuleError):s.action("/api/order",{"side":"blue","order":{"unit_id":"R-D1","type":"hold"}})
        self.assertEqual(s.game,before)
    def test_reload_after_one_side_commits_reproduces_play(self):
        live = Session()
        live.action("/api/order", {
            "side": "blue",
            "order": {"unit_id": "B-D1", "type": "march", "target": [6, 3]},
        })
        live.action("/api/commit", {"side": "blue"})
        restored = Session()
        saved = json.loads(json.dumps(live.game))
        restored.action("/api/load", {"side": "red", "save": saved})
        self.assertEqual(restored.game, live.game)

        for action, side in [("/api/commit", "red"), ("/api/local-opponent", "blue")]:
            expected = live.action(action, {"side": side})
            self.assertEqual(restored.action(action, {"side": side}), expected)
            self.assertEqual(restored.game, live.game)
        self.assertEqual(restored.game["turn"], 3)

    def test_replay_is_private_read_only_and_survives_load(self):
        session = Session()
        self.assertEqual(session.action("/api/replay", {"side":"blue"}), [])
        session.action("/api/local-opponent", {"side":"blue"})
        saved = json.loads(json.dumps(session.game))
        for side in ("blue", "red"):
            frames = session.action("/api/replay", {"side":side})
            self.assertEqual([f["tick"] for f in frames], list(range(25)))
            for frame in frames:
                self.assertTrue(all(u["side"] == side for u in frame["units"]))
                for contact in frame["contacts"]:
                    self.assertNotIn("order", contact)
                    self.assertNotIn("strength", contact)
            frames[0]["units"].clear()
        self.assertEqual(session.game, saved)
        restored = Session()
        restored.action("/api/load", {"side":"red", "save":saved})
        self.assertEqual(restored.action("/api/replay", {"side":"red"}), saved["replay"]["red"])
        restored.action("/api/local-opponent", {"side":"blue"})
        self.assertEqual(restored.action("/api/replay", {"side":"blue"})[0]["turn"], 2)

    def test_corps_plan_is_optional_and_respects_existing_routes(self):
        session = Session()
        session.action("/api/order", {"side":"blue", "order":{
            "unit_id":"B-D1", "type":"march", "target":[4, 3]}})
        before = copy.deepcopy(session.game)
        request = {"side":"blue", "hq":"B-C1", "mission":"attack", "target":[8, 3]}
        plan = session.action("/api/corps-plan", request)
        self.assertEqual(session.game, before)
        orders = [row["order"] for row in plan["proposals"]]
        self.assertEqual({o["unit_id"] for o in orders}, {"B-D2", "B-D3"})
        session.action("/api/import", {"side":"blue", "packet":{
            "side":"blue", "turn":plan["turn"], "orders":orders[:1]}})
        untouched = {"B-D1", orders[1]["unit_id"]}
        for uid in untouched:
            self.assertEqual(session.game["units"][uid], before["units"][uid])
        with self.assertRaises(RuleError):
            session.action("/api/corps-plan", dict(request, hq="R-C1"))

    def test_corps_plan_sync_and_recon(self):
        session = Session()
        request = {"side":"blue", "hq":"B-C1", "mission":"attack", "target":[8, 3]}
        plan = session.action("/api/corps-plan", request)
        self.assertEqual(len(plan["proposals"]), 2)
        self.assertEqual({row["order"]["attack_tick"] for row in plan["proposals"]}, {20})
        probe = session.action("/api/corps-plan", dict(request, mission="probe"))
        self.assertEqual(len(probe["proposals"]), 1)
        self.assertEqual(probe["proposals"][0]["order"]["type"], "probe")

    def test_save_restore(self):
        s=Session();saved=copy.deepcopy(s.game)
        s.action("/api/local-opponent",{"side":"blue"});self.assertEqual(s.game["turn"],2)
        s.action("/api/load",{"side":"blue","save":saved});self.assertEqual(s.game,saved)

if __name__=="__main__":unittest.main()
