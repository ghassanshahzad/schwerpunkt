"""Advice and local opponent decisions use only friendly reports."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.depot_trials import corridor
from tests.test_campaign import resolve
from tests.test_depots import cut, depot, open_at, stage
from tests.test_shared_traffic import add_second, march, trunk
from tests.test_ulm import ulm
from wargame import engine as e, quartermaster, supply
from wargame.server import ROOT, Session


class AdviceTests(unittest.TestCase):
    def test_proposal_is_optional_and_uses_actual_freight_limits(self):
        g = trunk()
        self.assertIsNone(quartermaster.advise(g,"blue"))
        add_second(g,6)
        before = copy.deepcopy(g)
        offer = quartermaster.advise(g,"blue")
        self.assertEqual(offer["formations"],2)
        self.assertEqual(offer["loads_per_hour"],8)
        self.assertEqual(offer["order"]["target"],[4,0])
        with self.assertRaises(e.RuleError):
            supply.Network(g).plan("blue",[],frozenset(),site=(4,0),spend=True)
        self.assertEqual(g,before)
        e.submit_orders(g,"blue",[],depot=offer["order"])
        self.assertIsNone(quartermaster.advise(g,"blue"))
        self.assertNotIn("depot",e.local_packet(g,"blue"))
        e.submit_orders(g,"blue",[],depot=None)
        open_at(g,4)
        self.assertIsNone(quartermaster.advise(g,"blue"))

    def test_unseen_bridge_and_enemy_do_not_change_advice(self):
        g = trunk()
        add_second(g,6)
        e.update_intelligence(g,report=False)
        other = copy.deepcopy(g)
        cut(other)
        red = next(u for u in other["units"].values() if u["side"]=="red")
        red["q"] = 9
        e.submit_orders(other,"red",[march(red["id"],7)])
        e.update_intelligence(other,report=False)
        self.assertEqual(e.observation(g,"blue"),e.observation(other,"blue"))
        self.assertIsNotNone(quartermaster.advise(g,"blue"))
        self.assertEqual(quartermaster.advise(g,"blue"),quartermaster.advise(other,"blue"))

    def test_continuing_columns_use_remaining_orders(self):
        g = trunk()
        u = g["units"]["B-D1"]
        u["q"] = 0
        e.submit_orders(g,"blue",[march(u["id"],6)])
        self.assertNotIn("unit_id",u["order"])
        before = copy.deepcopy(g)
        troops,_ = quartermaster.projected(g,e.observation(g,"blue"),[])
        self.assertEqual(e.pos(troops[0]),(6,0))
        quartermaster.advise(g,"blue")
        self.assertEqual(g,before)

    def test_departing_troops_do_not_request_freight_at_their_old_posts(self):
        g = e.new_game(ulm(),1805,doctrines=dict(blue="forward",red="depth"))
        orders = e.local_orders(g,"red")
        leaving = [o for o in orders if o["type"]=="exit"]
        self.assertTrue(leaving)
        troops,_ = quartermaster.projected(g,e.observation(g,"red"),orders)
        by_id = {u["id"]:e.pos(u) for u in troops}
        self.assertTrue(any(o["unit_id"] not in by_id for o in leaving))
        for order in leaving:
            uid = order["unit_id"]
            if uid in by_id:
                self.assertNotEqual(by_id[uid],e.pos(g["units"][uid]))
        offer = quartermaster.advise(g,"red",orders)
        gates = [e.pos(gate) for gate in g["scenario"]["breakout"]["exits"]]
        self.assertNotIn(tuple(offer["order"]["target"]),gates)

    def test_delay_on_reported_cut_offers_bypass_without_issuing_it(self):
        g = corridor(4,True)
        e.submit_orders(g,"blue",[],depot=stage(5))
        cut(g)
        resolve(g)
        g["units"]["B-D1"]["q"] = 4
        e.update_intelligence(g,report=False)
        offer = quartermaster.advise(g,"blue")
        self.assertEqual(offer["reason"],"detour")
        self.assertIn([3,1],e.depots.preview(g,"blue",offer["order"])["path"])
        self.assertNotIn([3,1],depot(g)["path"])
        self.assertIsNone(depot(g)["pending"])
        e.submit_orders(g,"blue",[],depot=offer["order"])
        resolve(g)
        self.assertEqual(depot(g)["at"],[4,0])
        resolve(g)
        self.assertEqual(depot(g)["at"],[5,0])
        self.assertEqual(depot(g)["phase"],"open")

    def test_player_preview_and_local_opponent(self):
        session = Session(ROOT/"scenarios"/"danube.json",seed=1805,doctrine="depth")
        before = copy.deepcopy(session.game)
        offer = session.action("/api/depot-advice",dict(side="red"))
        self.assertIsNotNone(offer)
        self.assertEqual(session.game,before)
        session.action("/api/local-opponent",dict(side="blue"))
        self.assertEqual(depot(session.game)["phase"],"base")
        self.assertNotEqual(session.game["depots"]["red"]["phase"],"base")
        self.assertTrue(e.validate_state(session.game))
        self.assertIsNone(quartermaster.advise(Session().game,"blue"))

    def test_file_workflow_uses_the_same_packet(self):
        with tempfile.TemporaryDirectory() as directory:
            save = Path(directory)/"trial.json"
            def command(name,*args):
                return subprocess.check_output(
                    [sys.executable,"-m","wargame.headless",name,save,*args],cwd=ROOT,text=True)

            command("new","--scenario","scenarios/danube.json","--red-doctrine","depth","--seed","1805")
            original = save.read_bytes()
            advice = json.loads(command("depot-advice","red"))
            self.assertEqual(original,save.read_bytes())
            g = json.loads(original)
            self.assertEqual(advice,quartermaster.advise(g,"red"))
            expected = e.local_packet(g,"red")["depot"]
            command("baseline","red")
            after = json.loads(save.read_bytes())
            self.assertEqual(after["depots"]["red"]["pending"],e.depots.preview(g,"red",expected))
            command("simulate")
            self.assertTrue(e.validate_state(json.loads(save.read_bytes())))


class InterdictionTests(unittest.TestCase):
    def raid_game(self,site=7,guard=False):
        g = trunk()
        g["units"]["B-D1"]["q"] = 5
        g["depots"]["red"].update(at=[site,0],phase="open")
        if guard:
            next(u for u in g["units"].values() if u["side"]=="red")["q"] = site
        g["scenario"]["objectives"] = [dict(q=1,r=0,name="Near",points=5)]
        g["control"] = {}
        e.update_intelligence(g,report=False)
        e.refresh_plans(g)
        return g

    def test_spare_column_can_seize_an_exposed_train(self):
        g = self.raid_game()
        packet = e.local_packet(g,"blue")
        self.assertIn([7,0],[o.get("target") for o in packet["orders"]])
        e.import_orders(g,"blue",packet)
        resolve(g)
        self.assertEqual(g["depots"]["red"]["lost"],120)

    def test_no_raid_on_unseen_or_guarded_train(self):
        for g in (self.raid_game(site=8),self.raid_game(guard=True)):
            orders = e.local_orders(g,"blue")
            self.assertNotIn(g["depots"]["red"]["at"],[o.get("target") for o in orders])
