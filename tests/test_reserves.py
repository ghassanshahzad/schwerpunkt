"""Standing reaction orders must use the same reports and travel as a player."""
import copy
import json
import unittest

from tests.test_campaign import resolve
from tests.test_engine import mini, order
from wargame import engine as e, forecast, reserves
from wargame.server import ROOT, Session


def sector():
    g = mini()
    g["scenario"].update(reserve_ticks=1,turn_hours=6)
    g["units"]["R"].update(q=4,r=2)
    g["contacts"] = {s:{} for s in e.SIDES}
    e.update_intelligence(g,report=False)
    return g


def watch(**kwargs):
    return dict({"type":"reserve","unit_id":"B","target":[2,2]},**kwargs)


class ReserveTests(unittest.TestCase):
    def test_wait_across_turn_and_cancel(self):
        g = sector()
        u = g["units"]["B"]
        u.update(cohesion=62,fatigue=32)
        e.submit_orders(g,"blue",[watch()])
        original = copy.deepcopy(u["order"])
        resolve(g)
        self.assertEqual(u["order"],original)
        self.assertEqual(u["cohesion"],62)
        self.assertEqual(u["fatigue"],26)
        self.assertEqual(e.pos(u),(1,2))
        own = e.observation(g,"blue")["units"][0]
        self.assertNotIn("step_ticks",own)
        self.assertIsNone(own["reserve_alert"])
        e.submit_orders(g,"blue",[dict(type="hold",unit_id="B")])
        g["units"]["R"].update(q=2)
        e.update_intelligence(g,report=False)
        resolve(g)
        self.assertEqual(e.pos(u),(1,2))

    def test_approach_vs_contact_and_one_release(self):
        for mode in ("approach","contact"):
            g = sector()
            g["units"]["R"].update(q=3)
            e.update_intelligence(g,report=False)
            packet = watch(watch=mode)
            preview = e.preview_route(g,"blue",packet)
            self.assertEqual(preview["minutes"],180)
            self.assertEqual(bool(preview["alert"]),mode=="approach")
            e.submit_orders(g,"blue",[packet])
            resolve(g)
            frames = g["replay"]["blue"]
            events = [ev for f in frames for ev in f["events"] if "released from reserve" in ev["message"]]
            if mode=="contact":
                self.assertFalse(events)
                self.assertEqual(e.pos(g["units"]["B"]),(1,2))
            else:
                self.assertEqual([ev["tick"] for ev in events],[1])
                self.assertEqual(frames[1]["units"][0]["order"]["progress"],0)
                self.assertEqual(frames[5]["units"][0]["q"],1)
                self.assertEqual(frames[6]["units"][0]["q"],2)
                self.assertEqual(g["units"]["B"]["order"]["prepared_minutes"],180)
                self.assertFalse(any("reserve" in ev["message"] for f in g["replay"]["red"] for ev in f["events"]))

    def test_only_current_reports_trigger(self):
        g = sector()
        g["units"]["R"].update(q=3)
        e.update_intelligence(g,report=False)
        g["units"]["R"].update(q=4)
        e.update_intelligence(g,report=False)
        self.assertFalse(g["contacts"]["blue"]["R"]["current"])
        # A hidden counter's private position, destination and stance cannot trigger.
        g["units"]["R"].update(q=2)
        e.submit_orders(g,"blue",[watch(watch="approach")])
        reserves.release(g)
        self.assertEqual(g["units"]["B"]["order"]["type"],"reserve")
        e.update_intelligence(g,report=False)
        g["contacts"]["blue"]["R"]["retreating"] = True
        reserves.release(g)
        self.assertEqual(g["units"]["B"]["order"]["type"],"reserve")
        g["contacts"]["blue"]["R"]["kind"] = "army"
        del g["contacts"]["blue"]["R"]["retreating"]
        self.assertIsNone(reserves.alert(g,"blue",(2,2),"approach"))

    def test_moving_enemy_triggers_only_after_observation(self):
        g = sector()
        order(g,"red","R",(3,2))
        e.submit_orders(g,"blue",[watch(watch="approach")])
        resolve(g)
        frames = g["replay"]["blue"]
        self.assertEqual(frames[5]["units"][0]["order"]["type"],"reserve")
        self.assertEqual(frames[6]["units"][0]["order"]["type"],"march")
        self.assertEqual(frames[11]["units"][0]["order"]["type"],"defend")

    def test_engagement_at_post_or_garrison_triggers_support(self):
        for target in ((2,2),(3,2)):
            g = sector()
            helper = dict(g["units"]["B"],id="C",q=2)
            g["units"]["C"] = helper
            g["units"]["R"].update(q=3)
            e.start_contact(g,(3,2),[helper,g["units"]["R"]])
            self.assertEqual(reserves.alert(g,"blue",target,"contact"),"friendly troops in contact")
            e.submit_orders(g,"blue",[watch(target=list(target))])
            reserves.release(g)
            self.assertTrue(g["units"]["B"]["order"]["relieving"])

    def test_reserve_itself_pinned_and_broken(self):
        g = sector()
        e.submit_orders(g,"blue",[watch(watch="approach")])
        g["units"]["R"].update(q=2)
        e.start_contact(g,(1,2),list(g["units"].values()))
        e.update_intelligence(g,report=False)
        reserves.release(g)
        self.assertEqual(g["units"]["B"]["order"]["type"],"reserve")
        self.assertTrue(e.validate_state(g))
        g["engagements"].clear()
        e.retreat(g,g["units"]["B"],(1,2))
        self.assertEqual(g["units"]["B"]["order"]["type"],"hold")

    def test_group_preview_forced_and_save(self):
        session = Session(ROOT/"scenarios/danube.json")
        g = session.game
        packets = [watch(unit_id=i,target=[17,7],forced=True,watch="approach") for i in ("A-Kle","A-Fer")]
        routes = forecast.group(g,"red",packets)
        self.assertTrue(all("forced_estimate" in row and "sustainment" in row for row in routes))
        e.submit_orders(g,"red",packets)
        view = e.observation(g,"red")
        self.assertIn("reserve",view["rules"]["order_types"])
        for u in view["units"]:
            if u["order"]["type"]=="reserve":
                self.assertEqual(u["freight_estimate"]["activity"],"rest")
        old = json.loads(json.dumps(g))
        session.action("/api/load",dict(save=old))
        self.assertEqual(g,session.game)
        resolve(g)
        resolve(session.game)
        self.assertEqual(g,session.game)
        self.assertTrue(all(g["units"][uid]["order"]["type"]=="reserve" for uid in ("A-Kle","A-Fer")))

    def test_hq_delay_measured_at_release(self):
        g = sector()
        g["scenario"].update(corps_range=1,command_delay_ticks=3)
        g["units"]["H"] = dict(g["units"]["B"],id="H",kind="corps",q=1)
        g["units"]["B"]["parent"] = "H"
        packet = watch(watch="approach")
        self.assertEqual(e.preview_route(g,"blue",packet)["response_minutes"],30)
        e.submit_orders(g,"blue",[packet])
        g["units"]["H"].update(q=0,r=0)
        g["units"]["R"].update(q=3)
        e.update_intelligence(g,report=False)
        reserves.release(g)
        self.assertEqual(g["units"]["B"]["order"]["command_wait"],4)
        g["units"]["R"].update(q=4)
        e.update_intelligence(g,report=False)
        resolve(g)
        self.assertEqual(g["replay"]["blue"][9]["units"][0]["q"],2)

    def test_invalid_orders_and_saves(self):
        with self.assertRaises(e.RuleError):
            e.submit_orders(mini(),"blue",[watch()])
        for bad in [watch(watch="anything"),watch(watch="contact",type="march"),watch(attack_tick=6),
                    watch(target=[1,2]),watch(unit_id="R")]:
            with self.assertRaises(e.RuleError):
                e.submit_orders(sector(),"blue",[bad])
        for settings in [dict(kind="army"),dict(kind="corps"),dict(cooldown=1)]:
            g = sector()
            g["units"]["B"].update(settings)
            with self.assertRaises(e.RuleError):
                e.submit_orders(g,"blue",[watch()])
        for change in [dict(watch="bad"),dict(path=[]),dict(command_wait=2),dict(progress=1),dict(target=[1,3])]:
            g = sector()
            e.submit_orders(g,"blue",[watch()])
            g["units"]["B"]["order"].update(change)
            with self.assertRaises(e.RuleError):
                e.validate_state(g)
