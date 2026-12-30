import copy
import json
import unittest

from tests.test_campaign import resolve
from tests.test_engine import order
from tests.test_supply import crossing
from tests.test_ulm import ulm
from wargame import engine as e, supply
from wargame.server import Session


def river():
    g = crossing()
    g["scenario"]["bridges"] = dict(cut_ticks=4, repair_ticks=10, sites=[dict(q=4,r=1,name="Mill")])
    g["units"]["R"].update(side="blue", name="Pioneers")
    g["contacts"] = {s:{} for s in e.SIDES}
    e.update_intelligence(g, report=False)
    supply.Network(g).deliver(g, initial=True)
    e.validate_state(g)
    return g


class BridgeTests(unittest.TestCase):
    def test_bank_party_cuts_and_restores_supply_and_stays_put(self):
        g = river()
        self.assertTrue(g["units"]["B"]["in_supply"])
        order(g, "blue", "R", (4,1), "demolish")
        self.assertEqual(e.preview_route(g,"blue",dict(unit_id="R",type="demolish",target=[4,1]))["minutes"],120)
        resolve(g)
        frames = g["replay"]["blue"]
        self.assertTrue(frames[3]["units"][0]["in_supply"])
        self.assertFalse(frames[4]["units"][0]["in_supply"])
        self.assertEqual(frames[4]["crossings"][0]["remaining"],10)
        self.assertNotIn("remaining", g["replay"]["red"][4]["crossings"][0])
        self.assertNotIn("Mill bridge", str(e.observation(g,"red")["events"]))
        g = json.loads(json.dumps(g))
        e.validate_state(g)
        self.assertFalse(e.can_enter(g,g["units"]["R"],(4,1)))
        order(g, "blue", "R", (4,1), "repair")
        resolve(g)
        frames = g["replay"]["blue"]
        self.assertFalse(frames[9]["units"][0]["in_supply"])
        self.assertTrue(frames[10]["units"][0]["in_supply"])
        self.assertFalse(g["bridge_damage"])
        self.assertEqual(e.pos(g["units"]["R"]), (5,1))
        self.assertEqual(g["units"]["R"]["order"], e.hold())

    def test_intercept_and_occupied_bridge_prevent_cut(self):
        g = river()
        g["units"]["B"].update(q=3, side="red")
        order(g,"blue","R",(4,1),"demolish")
        order(g,"red","B",(4,1))
        g["units"]["B"]["order"]["progress"] = 2
        resolve(g)
        self.assertFalse(g.get("bridge_damage"))
        self.assertEqual(e.pos(g["units"]["B"]),(4,1))
        self.assertIn("demolition cancelled",str(g["events"]))
        self.assertEqual(g["units"]["R"]["order"], e.hold())

    def test_enemy_contact_on_bank_interrupts_work(self):
        g = river()
        g["units"]["B"].update(q=6, side="red")
        order(g,"blue","R",(4,1),"demolish")
        order(g,"red","B",(5,1),"attack")
        g["units"]["B"]["order"]["progress"] = 2
        g["scenario"]["turn_hours"] = 2
        resolve(g)
        self.assertTrue(e.engagement_of(g, "R"))
        self.assertEqual(g["units"]["R"]["order"]["progress"],2)
        self.assertFalse(g.get("bridge_damage"))

    def test_two_columns_share_one_party_and_eta_matches_dawn(self):
        g = e.new_game(ulm())
        order(g,"red","A-Gyu",(10,10),"demolish")
        resolve(g)
        self.assertTrue(e.campaign.night(g))
        g["units"]["F-Oud"].update(q=10,r=11)
        movement = dict(unit_id="F-Loi", type="attack",target=[10,10])
        estimate = e.preview_route(g,"blue",movement)
        self.assertEqual(estimate["minutes"],840)
        self.assertEqual(estimate["repairs"],[[10,10]])
        self.assertEqual(estimate["end"],[10,11])
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[dict(movement,attack_tick=24)])
        e.submit_orders(g,"blue",[movement,dict(movement,unit_id="F-Oud")])
        resolve(g)
        frames = g["replay"]["blue"]
        self.assertEqual(frames[19]["crossings"][1]["remaining"],.5)
        self.assertEqual(frames[20]["crossings"][1]["remaining"],0)
        resolve(g)
        arrival = next(f for f in g["replay"]["blue"] if any(
            u["id"]=="F-Loi" and e.pos(u)==(10,10) for u in f["units"]))
        self.assertEqual((24+arrival["tick"])*30,estimate["minutes"])

    def test_last_report_and_preview_cannot_reveal_remote_work(self):
        g = river()
        g["units"]["R"].update(q=8, r=1)
        e.update_intelligence(g)
        hidden = copy.deepcopy(g)
        hidden["bridge_damage"] = {"4,1":10}
        e.update_intelligence(hidden)
        # A change in actual stock deliveries is legitimate intelligence.
        # With identical receipts, the entire view and every route are identical.
        self.assertEqual(e.observation(g,"blue"),e.observation(hidden,"blue"))
        data = dict(unit_id="B",type="march",target=[2,1])
        self.assertEqual(e.preview_route(g,"blue",data), e.preview_route(hidden,"blue",data))
        self.assertFalse(e.observation(hidden,"blue")["crossings"][0]["current"])
        hidden["units"]["R"].update(q=6)
        e.update_intelligence(hidden)
        self.assertEqual(e.preview_route(hidden,"blue",data)["repairs"],[[4,1]])
        hidden["units"]["R"].update(q=8)
        hidden["bridge_damage"].clear()
        e.update_intelligence(hidden)
        stale = e.observation(hidden,"blue")["crossings"][0]
        self.assertFalse(stale["current"])
        self.assertEqual(stale["remaining"],10)

    def test_hq_cannot_repair_or_flee_onto_damage(self):
        g = river()
        g["bridge_damage"] = {"4,1":10}
        g["units"]["R"]["kind"] = "army"
        e.update_intelligence(g)
        order(g,"blue","R",(4,1))
        resolve(g)
        self.assertEqual(e.pos(g["units"]["R"]),(5,1))
        self.assertEqual(g["bridge_damage"]["4,1"],10)
        with self.assertRaises(e.RuleError):
            order(g,"blue","R",(4,1),"repair")

    def test_invalid_orders_and_corrupt_save(self):
        g = river()
        for uid,target,kind in (("B",(4,1),"demolish"),("R",(5,0),"demolish"),("R",(4,1),"repair")):
            with self.assertRaises(e.RuleError):
                order(g,"blue",uid,target,kind)
        g["units"]["R"]["kind"]="cavalry"
        with self.assertRaises(e.RuleError):
            order(g,"blue","R",(4,1),"demolish")
        g["bridge_damage"] = {"4,1":11}
        with self.assertRaises(e.RuleError):
            e.validate_state(g)
        g["bridge_damage"] = {"4,1":10}
        g["units"]["R"].update(q=4)
        with self.assertRaises(e.RuleError):
            e.validate_state(g)

    def test_rear_guard_reacts_to_visible_pursuit(self):
        g = e.new_game(ulm(), doctrines={"red":"depth"})
        orders = e.local_orders(g, "red")
        self.assertIn(dict(unit_id="A-Gyu", type="demolish", target=[10,10]), orders)
        e.submit_orders(g,"red",orders)
        masked = e.new_game(ulm(), doctrines={"red":"depth"})
        masked["contacts"]["red"] = {}
        orders = e.local_orders(masked, "red")
        self.assertFalse(any(o["type"] == "demolish" for o in orders))

    def test_first_edition_save_upgrades_with_open_bridges(self):
        session = Session()
        session.action("/api/reset",dict(scenario="ulm"))
        legacy = ulm()
        legacy.pop("bridges")
        restored = session.action("/api/load",{"save":e.new_game(legacy),"side":"red"})
        self.assertEqual(len(restored["crossings"]),3)
        self.assertEqual(restored["crossings"][1]["remaining"],0)
        self.assertTrue(e.validate_state(session.game))
