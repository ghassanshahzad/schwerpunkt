"""Movement, dispatch and wagon queues on the same roads."""
import copy
import json
import unittest

from tests.test_campaign import resolve
from tests.test_depots import depot, road, open_at, stage
from wargame import engine as e, supply, traffic


def trunk(**kwargs):
    return road(edition="napoleonic-v7",**kwargs)


def march(uid, q, kind="march"):
    return dict(unit_id=uid,type=kind,target=[q,0])


def add_second(g,q):
    u = copy.deepcopy(g["units"]["B-D1"])
    u.update(q=q,id="B-D2")
    g["units"][u["id"]] = u
    return u


class RoadUseTests(unittest.TestCase):
    def test_column_then_wagons_queue_and_balance(self):
        g = trunk()
        g["units"]["B-D1"]["q"] = 0
        e.submit_orders(g,"blue",[march("B-D1",6)],depot=stage(6))
        resolve(g)
        frames = g["replay"]["blue"]
        self.assertEqual([f["depot"]["queue"] for f in frames[5:9]],[0,1,2,0])
        self.assertEqual(frames[3]["units"][0]["q"],1)
        self.assertEqual(frames[8]["depot"]["at"],[1,0])
        self.assertEqual(frames[8]["road_traffic"][-1]["kind"],"wagons")
        self.assertTrue(all(not f["road_traffic"] for f in g["replay"]["red"]))
        self.assertEqual(depot(g)["loads"],120)
        self.assertEqual(depot(g)["phase"],"unloading")
        copy_g=json.loads(json.dumps(g))
        self.assertTrue(e.validate_state(copy_g))
        for game in (g,copy_g):
            resolve(game)
        self.assertEqual(g,copy_g)
        self.assertEqual(depot(g)["phase"],"open")

    def test_wagons_in_front_delay_troops_and_do_not_charge_waiting_as_marching(self):
        g = trunk()
        u = g["units"]["B-D1"]
        u.update(q=0)
        # Baggage clears its first road at +0h30. Troops are due at +1h30.
        depot(g).update(at=[0,0],phase="moving",path=[[1,0]],progress=2)
        e.submit_orders(g,"blue",[march("B-D1",1)])
        resolve(g)
        frames = g["replay"]["blue"]
        self.assertEqual([f["units"][0]["q"] for f in frames[3:7]],[0,0,0,1])
        self.assertEqual(frames[4]["units"][0]["freight"]["activity"],"rest")
        self.assertEqual(frames[5]["units"][0]["fatigue"],frames[3]["units"][0]["fatigue"])

    def test_current_tick_and_expiry_on_cached_dispatch(self):
        g = trunk()
        net = supply.Network(g)
        u = g["units"]["B-D1"]
        activity = {"B-D1":"battle"}
        net.deliver(g,activities=activity)
        self.assertEqual(u["freight"]["received"],9)
        traffic.book(g,"blue",(2,0),(3,0),"division")
        for i in range(5):
            net.deliver(g,activities=activity)
            self.assertEqual(u["freight"]["received"],5)
            self.assertEqual(u["supply"],100-(i+1)*2)
            view=e.observation(g,"blue")
            self.assertEqual(bool(view["road_traffic"]),i<4)
            traffic.start_interval(g,net.tiles,net.roads)
        self.assertEqual(g["traffic"],[])
        net.deliver(g,activities=activity)
        self.assertGreater(u["freight"]["received"],9)
        self.assertGreater(u["supply"],90)

    def test_local_rating_and_army_privacy(self):
        g=trunk()
        g["scenario"]["supply"]["limits"]=[dict(kind="crossing",at=[3,0],capacity=8)]
        normal=e.observation(g,"red")
        traffic.book(g,"blue",(2,0),(3,0),"wagons")
        self.assertEqual(normal,e.observation(g,"red"))
        net=supply.Network(g)
        net.deliver(g,activities={"B-D1":"battle"})
        self.assertEqual(g["units"]["B-D1"]["freight"]["received"],6)
        self.assertEqual(e.observation(g,"blue")["road_traffic"][0]["ticks"],4)
        self.assertEqual(net.local["crossing",(3,0)],8)

    def test_field_issue_uses_the_same_residual_transport(self):
        g=trunk(reach=1)
        open_at(g,2)
        traffic.book(g,"blue",(2,0),(3,0),"division")
        supply.Network(g).deliver(g,activities={"B-D1":"battle"})
        self.assertEqual(g["units"]["B-D1"]["freight"]["field"],5)
        self.assertEqual(depot(g)["loads"],117.5)

    def test_different_roads_same_crossing(self):
        g=trunk()
        g["units"]["B-D1"]["q"]=2
        add_second(g,4)
        e.submit_orders(g,"blue",[march("B-D1",3),march("B-D2",3)])
        resolve(g)
        frames=g["replay"]["blue"]
        arrivals=[next(f["tick"] for f in frames if any(u["id"]==uid and u["q"]==3 for u in f["units"]))
                  for uid in ("B-D1","B-D2")]
        self.assertEqual(arrivals,[4,9])

    def test_joint_assault_is_exempt_and_no_tail_before_capture(self):
        g=trunk()
        g["units"]["B-D1"]["q"]=2
        add_second(g,4)
        g["units"]["R-D1"]["q"]=3
        e.submit_orders(g,"blue",[dict(march(uid,3,"attack"),attack_tick=6) for uid in ("B-D1","B-D2")])
        resolve(g)
        frame=g["replay"]["blue"][6]
        self.assertTrue(all(u["engaged"] for u in frame["units"]))
        self.assertEqual(frame["road_traffic"],[])

    def test_failed_entry_does_not_tie_up_transport(self):
        g=trunk()
        g["units"]["B-D1"]["q"]=2
        g["units"]["R-D1"]["q"]=3
        e.submit_orders(g,"blue",[march("B-D1",3)])
        resolve(g)
        frame=g["replay"]["blue"][4]
        self.assertTrue(frame["units"][0]["engaged"])
        self.assertFalse(frame["road_traffic"])

    def test_different_edition_leaves_traffic_separate(self):
        g=road()
        g["units"]["B-D1"]["q"]=0
        e.submit_orders(g,"blue",[march("B-D1",6)],depot=stage(6))
        resolve(g)
        frame=g["replay"]["blue"][6]
        self.assertNotIn("road_traffic",frame)
        self.assertEqual(frame["depot"]["at"],[1,0])

    def test_bad_settings_and_overlapping_records(self):
        g=trunk()
        for field,value in (("division",0),("division",True),("wagons",1),("wagons",float("nan"))):
            other=copy.deepcopy(g)
            other["scenario"]["road_use"][field]=value
            with self.assertRaises(e.RuleError):
                e.validate_state(other)
        for record in (["blue",[4,0],[3,0],2,"wagons"],["red",[2,0],[3,0],1,"staff"],
                       ["red",[0,0],[1,0],6,"wagons"]):
            g["traffic"]=[["blue",[2,0],[3,0],5,"division"],record]
            with self.assertRaises(e.RuleError):
                e.validate_state(g)

    def test_optional_clear_roads_disable_both_kinds_of_traffic(self):
        for gap in (0,1):
            g=trunk(additional={"column_ticks":gap})
            g["units"]["B-D1"]["q"]=0
            e.submit_orders(g,"blue",[march("B-D1",6)],depot=stage(6))
            resolve(g)
            self.assertFalse(g.get("traffic"))
            self.assertEqual(g["replay"]["blue"][6]["depot"]["at"],[1,0])

    def test_concentrating_affects_stock_even_if_march_time_matches(self):
        from tests.traffic_trials import convoy
        for scale in (4,6):
            current = convoy(scale,True,"napoleonic-v7")
            separate = convoy(scale,False,"napoleonic-v7")
            previous = convoy(scale,True,"napoleonic-v6")
            self.assertEqual(current["arrival"],separate["arrival"])
            self.assertEqual(current["arrival"],previous["arrival"])
            self.assertEqual(separate["final"],100)
            self.assertEqual(round(current["final"]),74)
            self.assertGreater(previous["final"]-current["final"],10)

    def test_v6_moving_save_keeps_four_field_countdown(self):
        from wargame.server import ROOT, Session
        path = ROOT/"scenarios"/"danube.json"
        raw = json.loads(path.read_text())
        raw["ruleset"]="napoleonic-v6"
        g=e.new_game(raw)
        start,end=g["scenario"]["roads"][0]
        g["traffic"]=[["red",start,end,2]]
        e.submit_orders(g,"red",[],depot=dict(type="stage",target=[14,13]))
        session=Session(path)
        view=session.action("/api/load",dict(side="red",save=g))
        self.assertNotIn("road_traffic",view)
        self.assertNotIn("queue",view["depot"])
        resolve(session.game)
        self.assertEqual(session.game["scenario"]["ruleset"],"napoleonic-v6")
        self.assertEqual(session.game["depots"]["red"]["phase"],"moving")

    def test_reservations_survive_boundary_and_expire_without_movement(self):
        g=trunk()
        g["units"]["B-D1"]["q"]=0
        g["units"]["B-D1"]["cooldown"]=22
        e.submit_orders(g,"blue",[march("B-D1",1)])
        resolve(g)
        view=e.observation(g,"blue")
        self.assertEqual(view["road_traffic"],[dict(start=[0,0],end=[1,0],kind="division",ticks=4)])
        resume=json.loads(json.dumps(g))
        for game in (g,resume):
            resolve(game)
            self.assertFalse(game["traffic"])
            self.assertEqual(game["replay"]["blue"][1]["road_traffic"][0]["ticks"],3)
        self.assertEqual(g,resume)
