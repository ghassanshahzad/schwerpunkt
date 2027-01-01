"""Forward stocks, transfers and sighting boundaries on a single trunk road."""
import copy
import json
import unittest

from tests.test_campaign import dated, resolve
from wargame import depots, engine as e, forecast, supply
from wargame.server import ROOT, Session


def road(scale=4, *, start="1805-10-11T06:00", reach=28, additional=None, edition="napoleonic-v6"):
    sc = dated(start)
    n = 24//scale
    sc.update(id="trunk",ruleset=edition,hex_km=scale,width=n+5,height=1,
              tiles=[dict(q=q,r=0,terrain="ford" if q==n//2 else "plain") for q in range(n+5)],
              roads=[[[q,0],[q+1,0]] for q in range(n+4)],max_turns=10,
              supply=dict(blue=[[0,0]],red=[[n+4,0]],range_km=reach),
              bridges=dict(cut_ticks=3,repair_ticks=6,sites=[dict(q=n//2,r=0,name="Span")]),
              objectives=[dict(q=n,r=0,name="Town",points=10)])
    first,other = sc["units"]
    first.update(q=n,r=0,fatigue=0,strength=100)
    other.update(q=n+4,r=0)
    if additional:
        sc.update(additional)
    return e.new_game(sc)


def stage(q,**kw):
    return dict(type="stage",target=[q,0],**kw)


def depot(g):
    return g["depots"]["blue"]


def send(g,q):
    e.submit_orders(g,"blue",[],depot=stage(q))


def cut(g):
    g["bridge_damage"] = {e.objective_key(g["scenario"]["bridges"]["sites"][0]):6}


def open_at(g,q):
    depot(g).update(at=[q,0],phase="open")


class TransferTests(unittest.TestCase):
    def test_preview_matches_arrival_at_two_scales_and_across_nights(self):
        for scale in (4,6):
            for hour in ("06","18"):
                with self.subTest(scale=scale,hour=hour):
                    g = road(scale,start=f"1805-10-11T{hour}:00")
                    n = 24//scale
                    before = copy.deepcopy(g)
                    plan = depots.preview(g,"blue",stage(n))
                    self.assertEqual(g,before)
                    self.assertEqual(plan["path"][-1],[n,0])
                    send(g,n)
                    actual = []
                    for t in range(3):
                        resolve(g)
                        actual.extend(720*t+frame["tick"]*30 for frame in g["replay"]["blue"]
                                      if frame["depot"]["phase"]=="open")
                        if actual:
                            break
                    self.assertEqual(actual[0],plan["minutes"])
                    self.assertEqual(depot(g)["loads"],120)
                    self.assertFalse(any("enemy_depot" in f for f in g["replay"]["red"]))

    def test_cut_ahead_stops_wagons_then_reopens(self):
        g = road()
        send(g,6)
        cut(g)
        resolve(g)
        self.assertEqual(depot(g)["at"],[2,0])
        self.assertTrue(depot(g)["delay"])
        self.assertEqual(depot(g)["phase"],"moving")
        self.assertEqual(depot(g)["loads"],120)
        resumed = json.loads(json.dumps(g))
        self.assertTrue(e.validate_state(resumed))
        for game in (g,resumed):
            game["bridge_damage"].clear()
            resolve(game)
            resolve(game)
            self.assertEqual(depot(game)["phase"],"open")
        self.assertEqual(g,resumed)

    def test_cut_after_passage_leaves_the_remaining_delivery_intact(self):
        g = road()
        send(g,6)
        resolve(g)
        self.assertGreater(depot(g)["at"][0],3)
        self.assertNotEqual(depot(g)["phase"],"open")
        cut(g)
        resolve(g)
        self.assertEqual(depot(g)["phase"],"open")
        self.assertGreater(depot(g)["used"],0)
        self.assertFalse(g["units"]["B-D1"]["in_supply"])

    def test_real_move_revisable_without_replenishment(self):
        g = road()
        open_at(g,6)
        cut(g)
        supply.Network(g).deliver(g)
        d = depot(g)
        self.assertEqual(d["loads"],119)
        send(g,5)
        self.assertEqual(d["phase"],"open")
        self.assertEqual(d["pending"]["source"],[6,0])
        self.assertEqual(d["pending"]["minutes"],270)
        e.submit_orders(g,"blue",[],depot=None)
        self.assertIsNone(d["pending"])
        send(g,5)
        resolve(g)
        self.assertEqual(d["at"],[5,0])
        frames = g["replay"]["blue"]
        self.assertTrue(all(f["depot"]["loads"]==119 for f in frames[:9]))
        self.assertLess(frames[9]["depot"]["loads"],119)
        self.assertEqual(d["used"]+d["loads"],120)
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[],depot=stage(1,source=[0,0]))

    def test_replot_or_open_in_transit(self):
        g=road()
        send(g,6)
        cut(g)
        resolve(g)
        self.assertEqual(depot(g)["at"],[2,0])
        send(g,2)
        self.assertEqual(depot(g)["pending"]["minutes"],180)
        resolve(g)
        self.assertEqual(depot(g)["phase"],"open")
        self.assertEqual(depot(g)["at"],[2,0])
        self.assertEqual(depot(g)["used"],0)

    def test_conserved_on_capture_and_no_invisible_scout(self):
        g = road()
        open_at(g,5)
        cut(g)
        net = supply.Network(g)
        net.deliver(g)
        self.assertNotIn("enemy_depot",e.observation(g,"red"))
        self.assertEqual(e.observation(g,"blue")["contacts"],[])
        g["units"]["R-D1"].update(q=4)
        net.deliver(g)
        self.assertTrue(depot(g)["delay"])
        visible = e.observation(g,"red")["enemy_depot"]
        self.assertEqual(visible,dict(at=[5,0],open=True))
        g["units"]["R-D1"].update(q=5)
        net.deliver(g)
        d = depot(g)
        self.assertEqual((d["used"],d["lost"],d["loads"]),(1,119,0))
        self.assertNotIn("119",str(e.observation(g,"red")["events"]))
        self.assertNotIn("enemy_depot",e.observation(g,"red"))
        self.assertTrue(e.validate_state(g))
        with self.assertRaises(e.RuleError):
            send(g,6)

    def test_unseen_obstruction_does_not_affect_preview_or_report(self):
        g = road()
        other = copy.deepcopy(g)
        other["units"]["R-D1"].update(q=1)
        cut(other)
        e.update_intelligence(other,report=False)
        self.assertEqual(depots.preview(g,"blue",stage(6)),depots.preview(other,"blue",stage(6)))
        for game in (g,other):
            send(game,6)
        self.assertEqual(e.observation(g,"blue"),e.observation(other,"blue"))
        self.assertNotIn("pending",str(e.observation(g,"red").get("enemy_depot")))
        resolve(other)
        self.assertEqual(depot(other)["at"],[0,0])
        self.assertTrue(depot(other)["delay"])
        self.assertEqual(e.observation(other,"blue")["contacts"],[])

    def test_server_atomicity_and_pending_only_in_own_view(self):
        session = Session()
        g = session.game = road()
        order = dict(unit_id="B-D1",type="defend")
        packet = dict(turn=1,side="blue",orders=[order],depot=stage(6))
        original = copy.deepcopy(g)
        result = session.action("/api/preview-depot",dict(side="blue",depot=stage(6)))
        self.assertEqual(g,original)
        for invalid in (stage(3),stage(99),stage(2,source=[10,0]),stage(6,loads=999),{}):
            with self.assertRaises(e.RuleError):
                e.import_orders(g,"blue",dict(packet,depot=invalid))
            self.assertEqual(g,original)
        with self.assertRaises(e.RuleError):
            e.import_orders(g,"blue",dict(packet,orders=[order,order]))
        self.assertEqual(g,original)
        view = session.action("/api/import",dict(side="blue",packet=packet))
        self.assertEqual(view["depot"]["coverage"],result.pop("coverage"))
        self.assertEqual(view["depot"]["pending"],result)
        self.assertEqual(e.observation(session.game,"red"),e.observation(original,"red"))
        self.assertEqual(view["units"][0]["order"]["type"],"defend")
        e.commit(session.game,"blue")
        with self.assertRaises(e.RuleError):
            e.submit_orders(session.game,"blue",[],depot=None)
        self.assertTrue(e.validate_state(json.loads(json.dumps(session.game))))

    def test_malformed_save_or_profile(self):
        g = road()
        send(g,6)
        for change in (dict(used=1),dict(progress=1),dict(phase="open"),dict(lost=False),
                       dict(phase="lost",lost=120,loads=0,at=[1,0]),dict(delay=1),
                       dict(pending=dict(depot(g)["pending"],path=[[6,0]]))):
            invalid = copy.deepcopy(g)
            depot(invalid).update(change)
            with self.subTest(change=change),self.assertRaises(e.RuleError):
                e.validate_state(invalid)
        for k,v in (("loads",True),("range_km",0),("dispatch",float("nan")),("handling_minutes",25)):
            with self.assertRaises(e.RuleError):
                road(additional=dict(field_depot=dict(g["scenario"]["field_depot"],**{k:v})))


class FieldIssueTests(unittest.TestCase):
    def test_last_load_shared_by_arm_and_size_without_refill(self):
        g = road()
        open_at(g,6)
        cut(g)
        depot(g).update(loads=2.25,used=117.75)
        foot = g["units"]["B-D1"]
        horse = dict(foot,id="horse",kind="cavalry",strength=50)
        g["units"]["horse"] = horse
        net = supply.Network(g)
        net.deliver(g,activities={"B-D1":"battle","horse":"battle"})
        self.assertEqual(depot(g)["phase"],"empty")
        self.assertEqual(depot(g)["used"],120)
        # 4.5 loads/hour divided by the sum of the two load weights.
        for unit in (foot,horse):
            self.assertAlmostEqual(unit["freight"]["field"],4.5/1.75,places=5)
            self.assertFalse(unit["in_supply"])
        net.deliver(g)
        self.assertNotIn("field",foot["freight"])
        self.assertEqual(sum("reserve exhausted" in event["message"] for event in g["events"]),1)
        self.assertTrue(e.validate_state(g))

    def test_range_uses_road_distance_with_last_mile_interdiction(self):
        for scale,within in ((4,4),(6,3)):
            g = road(scale,reach=.1)
            n = 24//scale
            u = g["units"]["B-D1"]
            open_at(g,n)
            net = supply.Network(g)
            # Include an extra land hex for the test, with the enemy out of the sector.
            g["units"]["R-D1"].update(q=0)
            u.update(q=n+within)
            net.deliver(g)
            self.assertEqual(u["freight"]["field"],2)
            g["units"]["R-D1"].update(q=n+1)
            net.deliver(g)
            self.assertNotIn("field",u["freight"])
            g["units"]["R-D1"].update(q=0)
            u.update(q=n+within-1)
            open_at(g,n-2)
            net.deliver(g)
            self.assertNotIn("field",u["freight"])

    def test_same_road_cannot_carry_the_ration_twice(self):
        g = road()
        open_at(g,5)
        g["scenario"]["supply"]["limits"]=[dict(kind="road",at=[5,0],to=[6,0],capacity=3)]
        u = g["units"]["B-D1"]
        net = supply.Network(g)
        net.deliver(g,activities={"B-D1":"battle"})
        self.assertEqual(u["freight"]["received"],3)
        self.assertEqual(depot(g)["loads"],120)
        cut(g)
        net.deliver(g,activities={"B-D1":"battle"})
        self.assertEqual(u["freight"]["field"],3)
        self.assertEqual(depot(g)["loads"],118.5)
        self.assertEqual(u["supply"],94)

    def test_primary_then_fixed_then_field_and_no_scheduled_delivery(self):
        g = road()
        g["scenario"]["stores"] = [dict(q=6,r=0,loads=3,side="blue")]
        g["stores"] = {"6,0":3}
        g["scenario"]["relief"] = dict(side="blue",target=[6,0],points=10,turns=[1])
        g["deliveries"] = []
        open_at(g,6)
        net = supply.Network(g)
        u = g["units"]["B-D1"]
        u["supply"] = 50
        net.deliver(g)
        self.assertGreater(u["supply"],50)
        self.assertEqual(g["stores"]["6,0"],3)
        self.assertEqual(depot(g)["loads"],120)
        cut(g)
        before = u["supply"]
        net.deliver(g,activities={"B-D1":"battle"})
        self.assertEqual(u["freight"]["local"],6)
        self.assertEqual(u["freight"]["field"],3)
        self.assertEqual(u["supply"],before)
        self.assertEqual(depot(g)["loads"],118.5)
        self.assertEqual(g["stores"]["6,0"],0)
        supply.check_relief(g)
        self.assertEqual(g["deliveries"],[False])

    def test_preview_and_replay_never_debit_stock(self):
        g = road(reach=2)
        open_at(g,5)
        net = supply.Network(g)
        u = g["units"]["B-D1"]
        order = dict(unit_id=u["id"],type="march",target=[5,0])
        for _ in range(5):
            view = e.observation(g,"blue")
            self.assertEqual(view["units"][0]["freight_estimate"]["field"],2)
            self.assertNotIn("supply_route",view["units"][0])
            forecasts = forecast.group(g,"blue",[order])[0]["sustainment"]
            self.assertEqual(forecasts["battle"]["field"],9)
            self.assertFalse(forecasts["battle"]["linked"])
            e.battlefield(g,"blue",net)
        self.assertEqual(depot(g)["loads"],120)
        resolve(g)
        self.assertEqual(g["replay"]["blue"][0]["depot"]["loads"],120)
        self.assertEqual(g["replay"]["blue"][-1]["depot"]["loads"],96)
        self.assertEqual(depot(g)["loads"],96)
        self.assertEqual(u["supply"],100)


class MatchedDepotTrials(unittest.TestCase):
    def test_staging_across_scales_and_geographies(self):
        from tests.depot_trials import rows
        played = list(rows())
        self.assertEqual(len(played),24)
        for row in played:
            with self.subTest(**row):
                access = row["staged"] and row["cut"]=="after"
                self.assertEqual(row["linked"],row["bypass"] or row["cut"]=="never")
                self.assertEqual(row["issued"],(72 if row["bypass"] else 108) if access else 0)
                self.assertEqual(row["stock"],100 if row["cut"]=="never" or access
                                 else 28 if row["bypass"] else 0)
                self.assertEqual(row["issued"]+row["remaining"]+row["lost"],120)

    def test_reroute_around_reported_damage_and_no_silent_detour(self):
        from tests.depot_trials import corridor
        g = corridor(4,True)
        send(g,5)
        cut(g)
        resolve(g)
        self.assertTrue(depot(g)["delay"])
        self.assertEqual(depot(g)["path"][0],[3,0])
        # Sight the cut from a nearby screen, then plot again.
        g["units"]["B-D1"].update(q=4)
        e.update_intelligence(g,report=False)
        send(g,5)
        self.assertIn([3,1],depot(g)["pending"]["path"])
        self.assertNotIn([3,0],depot(g)["pending"]["path"])
        resolve(g)
        resolve(g)
        self.assertEqual(depot(g)["phase"],"open")


class DepotSessionTests(unittest.TestCase):
    def test_v5_save_keeps_old_supply_and_orders(self):
        for name in ("ulm","danube"):
            path = ROOT/"scenarios"/(name+".json")
            old = json.loads(path.read_text())
            old["ruleset"]="napoleonic-v5"
            g = e.new_game(old)
            session = Session(path)
            self.assertIn("depot",e.observation(session.game,"red"))
            view = session.action("/api/load",dict(side="red",save=g))
            self.assertNotIn("depot",view)
            self.assertNotIn("field_depot",view["scenario"])
            with self.assertRaises(e.RuleError):
                session.action("/api/preview-depot",dict(side="red",depot=stage(2)))
            resolve(session.game)
            self.assertNotIn("depot",session.game["replay"]["red"][-1])

    def test_save_load_during_transfer_and_no_future_sightings(self):
        session = Session(ROOT/"scenarios"/"danube.json",seed=1805)
        packet = dict(turn=1,side="red",orders=[],depot=dict(type="stage",target=[14,13],source=[18,18]))
        session.action("/api/import",dict(side="red",packet=packet))
        g = session.game
        resolve(g)
        saved = json.loads(json.dumps(g))
        view = session.action("/api/load",dict(side="red",save=saved))
        self.assertEqual(view["depot"]["phase"],"moving")
        self.assertEqual(view["depot"]["minutes"],1050)
        self.assertIn([14,13],view["depot"]["coverage"])
        for game in (g,saved):
            resolve(game)
            resolve(game)
            frames = game["replay"]["red"]
            self.assertEqual(frames[0]["depot"]["minutes"],330)
            self.assertEqual(frames[10]["depot"]["minutes"],30)
            self.assertEqual(frames[11]["depot"]["phase"],"open")
            self.assertFalse(any("enemy_depot" in f for f in game["replay"]["blue"]))
        self.assertEqual(g,saved)
