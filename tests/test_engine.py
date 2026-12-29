import copy
import json
import random
import unittest
from pathlib import Path
from wargame import engine as e

ROOT=Path(__file__).resolve().parents[1]
def scenario():
    return e.load_scenario(ROOT/"scenarios"/"crossroads.json")

def mini():
    sc=scenario()
    sc.pop("supply", None)
    sc.update(width=5,height=5,tiles=[{"q":q,"r":r,"terrain":"plain"} for q in range(5) for r in range(5)],roads=[],max_turns=10,turn_hours=1,tick_minutes=30,objectives=[{"q":2,"r":2,"name":"Central","points":30}])
    base={"kind":"infantry","strength":100,"max_strength":100,"experience":60,"cohesion":100,"morale":90,"parent":None}
    sc["units"]=[dict(base,id="B",name="Blue division",side="blue",q=1,r=2),dict(base,id="R",name="Red division",side="red",q=3,r=2)]
    return e.new_game(sc)

def order(g,s,uid,target,typ="march",stance="balanced",path=None):
    o={"unit_id":uid,"type":typ,"target":list(target),"stance":stance}
    if path is not None:o["path"]=path
    e.submit_orders(g,s,[o])

class ControlAndRoutingTests(unittest.TestCase):
    def test_crossing_then_leaving_flags_the_objective(self):
        g = mini()
        g["units"]["R"].update(q=4, r=4)
        g["scenario"]["turn_hours"] = 5
        order(g, "blue", "B", (3, 2), path=[[2, 2], [3, 2]])
        for side in e.SIDES:
            e.commit(g, side)
        e.resolve_turn(g)
        self.assertEqual(e.pos(g["units"]["B"]), (3, 2))
        objective = g["replay"]["blue"][-1]["objectives"][0]
        self.assertEqual(objective["observed_owner"], "blue")
        self.assertFalse(objective["garrisoned"])
        saved = json.loads(json.dumps(g))
        e.validate_state(saved)
        self.assertEqual(e.scores(saved)["blue"]["objectives"], 30)
        saved["units"]["B"].update(q=0, r=0)
        saved["units"]["R"].update(q=2, r=2, kind="army")
        e.update_control(saved)
        self.assertEqual(e.scores(saved)["blue"]["objectives"], 30)
        saved["units"]["R"]["kind"] = "cavalry"
        e.update_control(saved)
        e.update_intelligence(saved)
        self.assertEqual(e.scores(saved)["red"]["objectives"], 30)
        self.assertEqual(e.scores(saved)["blue"]["objectives"], 0)
        report = e.observation(saved, "blue")["objectives"][0]
        self.assertEqual((report["observed_owner"], report["last_owner"]), ("unknown", "blue"))

    def test_full_road_detour_and_manual_waypoint(self):
        g = mini()
        g["scenario"]["roads"] = [[[1, 2], [2, 2]], [[2, 2], [3, 2]]]
        data = dict(unit_id="B", type="attack", target=[3, 2])
        for uid in ("B2", "B3"):
            g["units"][uid] = dict(g["units"]["B"], id=uid, q=2)
        route = e.preview_route(g, "blue", data)
        self.assertNotIn([2, 2], route["path"])
        self.assertFalse(route["blocked"])
        data["via"] = [2, 3]
        via = e.preview_route(g, "blue", data)
        self.assertIn([2, 3], via["path"])
        e.submit_orders(g, "blue", [data])
        self.assertEqual(g["units"]["B"]["order"]["path"], via["path"])
        forced = dict(data, via=[2, 2])
        self.assertEqual(e.preview_route(g, "blue", forced)["blocked"], [[2, 2]])
        g["units"]["B3"]["kind"] = "corps"
        del data["via"]
        self.assertEqual(e.preview_route(g, "blue", data)["minutes"], 180)

    def test_no_detour_reports_wait(self):
        g = mini()
        for t in g["scenario"]["tiles"]:
            if t["r"] != 2:
                t["terrain"] = "river"
        for uid in ("B2", "B3"):
            g["units"][uid] = dict(g["units"]["B"], id=uid, q=2)
        route = e.preview_route(g, "blue", dict(unit_id="B", type="attack", target=[3, 2]))
        self.assertEqual(route["blocked"], [[2, 2]])


class ReliefTests(unittest.TestCase):
    def line(self):
        g = mini()
        g["units"]["R"].update(q=4, r=4)
        for uid, q in (("B2", 1), ("B3", 2), ("B4", 2)):
            g["units"][uid] = copy.deepcopy(g["units"]["B"])
            g["units"][uid].update(id=uid, q=q)
        return g

    def march(self, game, uid, q, progress=4):
        order(game, "blue", uid, (q, 2))
        game["units"][uid]["order"]["progress"] = progress

    def test_reciprocal_moves_wait_for_slower_partner(self):
        g = self.line()
        self.march(g, "B", 2)
        self.march(g, "B4", 1, 3)
        e.resolve_movement(g)
        self.assertEqual(g["units"]["B"]["q"], 1)
        e.resolve_movement(g)
        self.assertEqual(g["units"]["B"]["q"], 2)
        self.assertEqual(g["units"]["B4"]["q"], 1)
        self.assertEqual(g["units"]["B"]["cohesion"], 99.4)
        e.validate_state(g)

    def test_column_enters_vacated_hex_in_both_directions(self):
        for rear, front, clear in ((1, 2, 3), (2, 1, 0)):
            g = self.line()
            first, second = ("B", "B3") if rear == 1 else ("B3", "B")
            self.march(g, first, front)
            self.march(g, second, clear)
            e.resolve_movement(g)
            self.assertEqual(g["units"][first]["q"], front)
            self.assertEqual(g["units"][second]["q"], clear)
            e.validate_state(g)

    def test_interception_stops_relief(self):
        g = self.line()
        g["units"]["R"].update(q=3, r=2)
        self.march(g, "B", 2)
        self.march(g, "B4", 1)
        order(g, "red", "R", (2, 2), typ="attack")
        g["units"]["R"]["order"]["progress"] = 4
        e.resolve_movement(g)
        self.assertEqual(g["units"]["B"]["q"], 1)
        self.assertEqual(g["units"]["B4"]["q"], 2)
        self.assertTrue(e.engagement_of(g, "B4"))
        e.validate_state(g)


class PlanningTests(unittest.TestCase):
    def test_preview_does_not_issue_order(self):
        game = mini()
        game["scenario"]["turn_hours"] = 3
        before = copy.deepcopy(game)
        data = {"unit_id": "B", "type": "march", "target": [3, 2]}
        route = e.preview_route(game, "blue", data)
        self.assertEqual(route["minutes"], 300)
        self.assertEqual(route["end"], [2, 2])
        self.assertEqual(game, before)
        with self.assertRaises(e.RuleError):
            e.preview_route(game, "red", data)

    def test_defender_retreats_clear_of_attacker(self):
        game = mini()
        defender = game["units"]["R"]
        defender["q"] = 2
        e.retreat(game, defender, (2, 2))
        self.assertEqual(e.distance(e.pos(defender), (1, 2)), 2)

    def test_battle_figures_are_private(self):
        game = mini()
        e.start_contact(game, (2, 2), list(game["units"].values()))
        e.resolve_combat(game, random.Random(8))
        for side in e.SIDES:
            reports = e.observation(game, side)["battles"]
            text = json.dumps(reports)
            self.assertIn(side.title() + " division", text)
            self.assertIn("cohesion 100", text)
            self.assertNotIn(e.enemy(side).title() + " division", text)


class CoordinatedAttackTests(unittest.TestCase):
    def setUp(self):
        self.game = mini()
        self.game["scenario"]["turn_hours"] = 6
        self.game["units"]["B2"] = dict(self.game["units"]["B"], id="B2", name="Second", q=4)
        self.orders = [{"unit_id": uid, "type": "attack", "target": [3, 2], "attack_tick": 11}
                       for uid in ("B", "B2")]

    def test_different_routes_make_contact_together(self):
        e.submit_orders(self.game, "blue", self.orders)
        game = json.loads(json.dumps(self.game))
        e.validate_state(game)
        for side in e.SIDES:
            e.commit(game, side)
        e.resolve_turn(game)
        rows = [r for r in e.observation(game, "blue")["battles"] if r["kind"] == "battle"]
        self.assertEqual([r["tick"] for r in rows], [11, 12])
        self.assertEqual({d["id"] for d in rows[0]["details"]}, {"B", "B2"})
        self.assertEqual(rows[0]["details"][0]["factors"]["flanking"], 1.15)
        self.assertNotIn("flanking", json.dumps(e.observation(game, "red")["battles"]))
        self.assertNotIn("attack_tick", game["units"]["B"]["order"])

    def test_stacked_low_cohesion_units_can_attack_together(self):
        game = self.game
        game["units"]["B2"].update(q=1, r=2, cohesion=20)
        e.submit_orders(game, "blue", self.orders)
        for side in e.SIDES:
            e.commit(game, side)
        e.resolve_turn(game)
        frame = game["replay"]["blue"][11]
        fight = next(entry for entry in frame["events"] if entry["kind"] == "battle")
        self.assertEqual({d["id"] for d in fight["details"]}, {"B", "B2"})
        self.assertFalse(next(u for u in frame["units"] if u["id"] == "B2")["engaged"])
        self.assertTrue(next(u for u in frame["units"] if u["id"] == "B")["engaged"])

    def test_invalid_time_rejects_entire_packet(self):
        before = copy.deepcopy(self.game)
        for value in (True, 0, 4, 13, "11", 6.5):
            self.orders[1]["attack_tick"] = value
            with self.assertRaises(e.RuleError):
                e.submit_orders(self.game, "blue", self.orders)
            self.assertEqual(self.game, before)

    def test_only_distinct_attack_directions_count(self):
        e.submit_orders(self.game, "blue", self.orders)
        left, right = (self.game["units"][uid] for uid in ("B", "B2"))
        left.update(q=4, r=2)
        self.assertEqual(e.approach_bonus([left, right], (3, 2)), {})
        left.update(q=4, r=1)
        self.assertEqual(e.approach_bonus([left, right], (3, 2)), {"converging attack": 1.05})
        left["order"]["type"] = "march"
        self.assertEqual(e.approach_bonus([left, right], (3, 2)), {})


class DefenceAndFatigueTests(unittest.TestCase):
    def setUp(self):
        self.game = mini()
        self.unit = self.game["units"]["B"]

    def resolve(self):
        for side in e.SIDES:
            e.commit(self.game, side)
        e.resolve_turn(self.game)

    def test_defence_builds_persists_and_clears(self):
        defend = {"unit_id":"B", "type":"defend"}
        e.submit_orders(self.game, "blue", [defend])
        self.resolve()
        self.assertEqual(self.unit["order"]["prepared_minutes"], 60)
        self.assertEqual(e.combat_modifiers(self.unit, "hill", True)["prepared defence"], 1.05)
        self.assertNotIn("prepared defence", e.combat_modifiers(self.unit, "hill", False))
        e.submit_orders(self.game, "blue", [defend])
        for _ in range(4):
            self.resolve()
        self.assertEqual(self.unit["order"]["prepared_minutes"], 240)
        order(self.game, "blue", "B", (2, 2))
        self.assertNotIn("prepared_minutes", self.unit["order"])

    def test_planning_revisions_preserve_preparation_until_resolution(self):
        defend = [{"unit_id":"B", "type":"defend"}]
        e.submit_orders(self.game, "blue", defend)
        self.resolve()
        order(self.game, "blue", "B", (2, 2))
        game = json.loads(json.dumps(self.game))
        e.validate_state(game)
        e.submit_orders(game, "blue", defend)
        self.assertEqual(game["units"]["B"]["order"]["prepared_minutes"], 60)
        self.resolve()
        e.submit_orders(self.game, "blue", defend)
        self.assertEqual(self.unit["order"]["prepared_minutes"], 0)

    def test_late_probe_fights_two_intervals(self):
        game = self.game
        rng = random.Random(5)
        e.start_contact(game, (2, 2), list(game["units"].values()))
        for _ in range(3):
            e.resolve_combat(game, rng)
        probe = dict(self.unit, id="B2", r=3)
        game["units"]["B2"] = probe
        order(game, "blue", "B2", (2, 2), typ="probe")
        e.start_contact(game, (2, 2), [probe])
        for _ in range(2):
            e.resolve_combat(game, rng)
            self.assertTrue(e.engagement_of(game, "B2"))
        e.resolve_combat(game, rng)
        self.assertIsNone(e.engagement_of(game, "B2"))

    def test_contact_stops_preparation_and_adds_fatigue(self):
        e.submit_orders(self.game, "blue", [{"unit_id":"B", "type":"defend"}])
        self.resolve()
        self.game["units"]["R"]["q"] = 2
        e.start_contact(self.game, (1, 2), list(self.game["units"].values()))
        self.resolve()
        self.assertEqual(self.unit["order"]["prepared_minutes"], 60)
        self.assertEqual(self.unit["fatigue"], 6)
        report = e.observation(self.game, "blue")["battles"][-1]["details"][0]
        self.assertEqual(report["changes"]["fatigue"], [3, 6])
        self.assertEqual(report["factors"]["prepared defence"], 1.05)

    def test_travel_and_recovery(self):
        self.unit["fatigue"] = 98
        order(self.game, "blue", "B", (2, 2))
        self.resolve()
        self.assertEqual(self.unit["fatigue"], 100)
        self.assertAlmostEqual(e.combat_modifiers(self.unit, "plain", False)["fatigue"], .7)
        e.submit_orders(self.game, "blue", [{"unit_id":"B", "type":"defend"}])
        self.resolve()
        self.assertEqual(self.unit["fatigue"], 99)
        e.submit_orders(self.game, "blue", [{"unit_id":"B", "type":"hold"}])
        self.resolve()
        self.assertEqual(self.unit["fatigue"], 95)

    def test_legacy_fatigue_and_hq_restriction(self):
        del self.unit["fatigue"]
        e.validate_state(self.game)
        self.assertEqual(self.unit["fatigue"], 0)
        self.unit["kind"] = "army"
        with self.assertRaises(e.RuleError):
            e.submit_orders(self.game, "blue", [{"unit_id":"B", "type":"defend"}])


class BattleReportTests(unittest.TestCase):
    def test_estimate_only_at_end_and_survives_reload(self):
        game = mini()
        e.start_contact(game, (2, 2), list(game["units"].values()))
        rng = random.Random(17)
        for _ in range(5):
            e.resolve_combat(game, rng)
        self.assertNotIn("enemy_losses", e.observation(game, "blue")["battles"][-1])
        game = json.loads(json.dumps(game))
        order(game, "red", "R", (4, 2), typ="withdraw")
        e.resolve_combat(game, rng)
        report = next(row for row in reversed(e.observation(game, "blue")["battles"]) if row["kind"] == "battle")
        self.assertEqual(report["enemy_losses"], "light")
        self.assertNotIn("Red division", json.dumps(report))
        self.assertNotIn("losses", report)

    def test_rout_delays_movement_longer_than_forced_retreat(self):
        for morale, cooldown in [(20, 9), (90, 3)]:
            game = mini()
            unit = game["units"]["B"]
            unit.update(cohesion=23, morale=morale)
            e.start_contact(game, (2, 2), list(game["units"].values()))
            e.resolve_combat(game, random.Random(5))
            self.assertEqual(unit["cooldown"], cooldown)
            self.assertEqual(unit["order"]["type"], "hold")

    def test_ford_limits_stacked_power(self):
        unit = mini()["units"]["B"]
        stack = [unit, dict(unit, id="B2")]
        self.assertLess(e.exposure(stack, "ford")[(1, 2)], e.exposure(stack, "plain")[(1, 2)])
        stack[1]["r"] = 3
        self.assertEqual(e.exposure(stack, "ford")[(1, 2)], 1)


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.game = mini()
        self.game["units"]["R"].update(q=2, r=1)
        self.blue = self.game["units"]["B"]
        self.target = (2, 2)

    def test_delayed_once_and_reported_only_to_mover(self):
        order(self.game, "blue", "B", self.target)
        self.blue["order"]["progress"] = 4
        e.resolve_movement(self.game)
        self.assertEqual(e.pos(self.blue), (1, 2))
        self.assertIn("enemy control", str(e.observation(self.game, "blue")["events"]))
        self.assertNotIn("enemy control", str(e.observation(self.game, "red")["events"]))
        e.resolve_movement(self.game)
        self.assertEqual(e.pos(self.blue), self.target)
        self.assertEqual(self.blue["fatigue"], 1)

    def test_withdraw_hq_and_disabled_rule(self):
        for kind, command, delay in [("infantry", "withdraw", 1), ("army", "march", 1),
                                     ("infantry", "march", 0)]:
            game = copy.deepcopy(self.game)
            game["units"]["R"]["kind"] = kind
            game["scenario"]["control_delay_ticks"] = delay
            order(game, "blue", "B", self.target, command)
            game["units"]["B"]["order"]["progress"] = 4
            e.resolve_movement(game)
            self.assertEqual(e.pos(game["units"]["B"]), self.target)

    def test_preview_ignores_hidden_positions(self):
        self.game["units"]["R"].update(q=4, r=1)
        data = dict(unit_id="B", type="march", target=[4, 2])
        self.assertNotIn([4, 1], e.observation(self.game, "blue")["visible_hexes"])
        preview = e.preview_route(self.game, "blue", data)
        self.game["units"]["R"].update(q=4, r=4)
        self.assertEqual(e.preview_route(self.game, "blue", data), preview)

    def test_scheduled_delay_survives_turn_and_save(self):
        self.game["scenario"].update(turn_hours=2.5, control_delay_ticks=2)
        e.submit_orders(self.game, "blue", [
            dict(unit_id="B", type="attack", target=list(self.target), attack_tick=5)])
        for side in e.SIDES:
            e.commit(self.game, side)
        e.resolve_turn(self.game)
        self.assertIn("missed the attack time", str(e.observation(self.game, "blue")["events"]))
        restored = json.loads(json.dumps(self.game))
        e.validate_state(restored)
        for game in (restored, self.game):
            e.resolve_movement(game)
            self.assertEqual(e.pos(game["units"]["B"]), (1, 2))
            e.resolve_movement(game)
            self.assertEqual(e.pos(game["units"]["B"]), self.target)
        self.assertEqual(restored, self.game)

    def test_direct_contact_takes_priority(self):
        self.game["units"]["R2"] = dict(self.game["units"]["R"], id="R2", r=2)
        order(self.game, "blue", "B", self.target, "attack")
        self.blue["order"]["progress"] = 4
        e.resolve_movement(self.game)
        self.assertTrue(e.engagement_of(self.game, "B"))


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.game = mini()
        self.game["scenario"].update(corps_range=1, army_range=1, turn_hours=4)
        self.unit = self.game["units"]["B"]
        self.game["units"]["C"] = dict(self.unit, id="C", kind="corps", q=1, r=0, parent="A")
        self.game["units"]["A"] = dict(self.unit, id="A", kind="army", q=3, r=0)
        self.unit["parent"] = "C"
        self.attack = dict(unit_id="B", type="attack", target=[2, 2])

    def test_preview_and_scheduled_arrival_agree(self):
        self.assertEqual(e.preview_route(self.game, "blue", self.attack)["minutes"], 210)
        with self.assertRaises(e.RuleError):
            e.submit_orders(self.game, "blue", [dict(self.attack, attack_tick=6)])
        e.submit_orders(self.game, "blue", [dict(self.attack, attack_tick=7)])
        for side in e.SIDES:
            e.commit(self.game, side)
        e.resolve_turn(self.game)
        frames = self.game["replay"]["blue"]
        self.assertEqual(frames[6]["units"][0]["q"], 1)
        self.assertEqual(frames[7]["units"][0]["q"], 2)
        self.assertEqual(frames[2]["units"][0]["fatigue"], 0)
        self.assertNotIn("received movement orders", str(e.observation(self.game, "red")["events"]))

    def test_ranges_at_boundary_and_persistent_orders(self):
        e.submit_orders(self.game, "blue", [self.attack])
        self.game["units"]["C"]["r"] = 1
        self.game["units"]["A"]["q"] = 2
        self.assertTrue(all(link["connected"] for link in e.command_links(self.game, self.unit)))
        self.assertEqual(self.unit["order"]["command_wait"], 2)
        self.assertEqual(e.preview_route(self.game, "blue", self.attack)["minutes"], 150)
        e.resolve_movement(self.game)
        game = json.loads(json.dumps(self.game))
        e.validate_state(game)
        self.assertEqual(game["units"]["B"]["order"]["command_wait"], 1)
        e.resolve_movement(game)
        self.assertNotIn("command_wait", game["units"]["B"]["order"])

    def test_local_and_independent_orders(self):
        for kind in ("hold", "defend"):
            e.submit_orders(self.game, "blue", [{"type":kind, "unit_id":"B"}])
            self.assertNotIn("command_wait", self.unit["order"])
        self.unit["parent"] = None
        self.assertEqual(e.command_links(self.game, self.unit), [])

    def test_missing_or_enemy_hq_cannot_disclose_location(self):
        for parent in ("missing", "R"):
            self.unit["parent"] = parent
            self.assertEqual(e.command_links(self.game, self.unit),
                             [{"from":"B", "to":None, "connected":False}])


class GeometryTests(unittest.TestCase):
    def test_hex_distance_and_neighbors(self):
        self.assertEqual(e.distance((0,0),(5,-5)),5)
        self.assertTrue(all(e.distance((2,2),p)==1 for p in e.neighbors((2,2))))
    def test_best_route_is_contiguous(self):
        g=e.new_game(scenario());a=e.pos(g["units"]["B-D1"]);b=(9,7)
        route=e.pathfind(g,a,b);self.assertEqual(route[-1],list(b))
        tiles,roads=e.maps(g);p=a
        for step in route:
            t=tuple(step);self.assertIsNotNone(e.edge_cost(tiles,roads,p,t));p=t
    def test_river_impassable(self):
        g=e.new_game(scenario());r=next(t for t in g["scenario"]["tiles"] if t["terrain"]=="river")
        with self.assertRaises(e.RuleError):e.pathfind(g,(1,1),e.pos(r))
    def test_road_faster(self):
        g=e.new_game(scenario());tiles,roads=e.maps(g)
        self.assertLess(e.edge_cost(tiles,roads,(2,3),(3,3)),e.COST[tiles[(3,3)]["terrain"]])

class OrderTests(unittest.TestCase):
    def test_wrong_side_invalid(self):
        g=mini()
        with self.assertRaises(e.RuleError):order(g,"blue","R",(2,2))
    def test_bad_turn_invalid(self):
        g=mini()
        with self.assertRaises(e.RuleError):e.import_orders(g,"blue",{"side":"blue","turn":2,"orders":[]})
    def test_packet_validates_atomically(self):
        g=mini();before=copy.deepcopy(g)
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[{"unit_id":"B","type":"march","target":[2,2]},{"unit_id":"R","type":"hold"}])
        self.assertEqual(g,before)
    def test_explicit_path_validation(self):
        g=mini()
        with self.assertRaises(e.RuleError):order(g,"blue","B",(4,4),path=[[4,4]])
        order(g,"blue","B",(2,3),path=[[2,2],[2,3]])
        self.assertEqual(g["units"]["B"]["order"]["path"],[[2,2],[2,3]])
    def test_lock_and_revise(self):
        g=mini();e.commit(g,"blue")
        with self.assertRaises(e.RuleError):order(g,"blue","B",(2,2))
        e.uncommit(g,"blue");order(g,"blue","B",(2,2))
    def test_requires_both_commitments(self):
        g=mini();e.commit(g,"blue")
        with self.assertRaises(e.RuleError):e.resolve_turn(g)
    def test_hq_cannot_attack(self):
        g=e.new_game(scenario())
        with self.assertRaises(e.RuleError):order(g,"blue","B-A",(3,7),typ="attack")

class ResolutionTests(unittest.TestCase):
    def test_evading_hq_cancels_queued_arrival(self):
        game = mini()
        hq = game["units"]["R"]
        hq.update(kind="corps", q=2)
        order(game, "blue", "B", (2, 2))
        order(game, "red", "R", (3, 2))
        for unit in game["units"].values():
            unit["order"]["progress"] = 4
        e.resolve_movement(game)
        self.assertEqual(e.pos(game["units"]["B"]), (2, 2))
        self.assertEqual(hq["order"]["type"], "hold")
        self.assertEqual(hq["cooldown"], 3)
        self.assertEqual(hq["cohesion"], 92)
        e.validate_state(game)

    def test_orders_persist_and_progress(self):
        g=mini();order(g,"blue","B",(2,2))
        e.commit(g,"blue");e.commit(g,"red");e.resolve_turn(g)
        self.assertEqual(g["turn"],2)
        self.assertEqual(g["units"]["B"]["order"]["progress"],2)
        self.assertEqual(e.pos(g["units"]["B"]),(1,2))
    def test_meeting_contact(self):
        g=mini()
        for s,uid in [("blue","B"),("red","R")]:
            order(g,s,uid,(2,2));g["units"][uid]["order"]["progress"]=4
        e.resolve_movement(g)
        self.assertEqual(len(g["engagements"]),1)
        self.assertEqual(e.pos(g["units"]["B"]),(1,2))
        self.assertEqual(e.pos(g["units"]["R"]),(3,2))
        e.resolve_combat(g,random.Random(5))
        self.assertLess(g["units"]["B"]["cohesion"],100);e.validate_state(g)
    def test_opposing_swap_is_contact(self):
        g=mini();g["units"]["R"]["q"]=2
        order(g,"blue","B",(2,2));order(g,"red","R",(1,2))
        for u in g["units"].values():u["order"]["progress"]=4
        e.resolve_movement(g)
        self.assertEqual(len(g["engagements"]),1)
        self.assertEqual(e.pos(g["units"]["B"]),(1,2))
        self.assertEqual(e.pos(g["units"]["R"]),(2,2));e.validate_state(g)
    def test_engagement_persists_over_turn_boundary(self):
        g=mini();order(g,"blue","B",(2,2));order(g,"red","R",(2,2))
        for u in g["units"].values():u["order"]["progress"]=4
        e.commit(g,"blue");e.commit(g,"red");e.resolve_turn(g)
        self.assertEqual(len(g["engagements"]),1)
        self.assertEqual(g["turn"],2)
    def test_withdrawal_breaks_contact(self):
        g=mini();order(g,"blue","B",(2,2));order(g,"red","R",(2,2))
        for u in g["units"].values():u["order"]["progress"]=4
        e.resolve_movement(g);order(g,"blue","B",(0,2),typ="withdraw")
        e.resolve_combat(g,random.Random(99))
        self.assertEqual(len(g["engagements"]),0)
        self.assertEqual(g["units"]["B"]["order"]["type"],"withdraw")
    def test_stacking_blocks_move(self):
        g=mini()
        for uid in ["B2","B3"]:
            u=copy.deepcopy(g["units"]["B"]);u.update(id=uid,q=2,r=2);g["units"][uid]=u
        order(g,"blue","B",(2,2));g["units"]["B"]["order"]["progress"]=4;e.resolve_movement(g)
        self.assertEqual(e.pos(g["units"]["B"]),(1,2));e.validate_state(g)
    def test_reproducible_and_scenario_end(self):
        a=e.new_game(scenario());b=json.loads(json.dumps(a))
        for i in range(a["scenario"]["max_turns"]):
            for g in [a,b]:
                for s in e.SIDES:e.submit_orders(g,s,e.local_orders(g,s));e.commit(g,s)
                e.resolve_turn(g)
            self.assertEqual(a,b)
        self.assertEqual(a["phase"],"ended");self.assertIsNotNone(a["result"])
    def test_batched_seed_stress(self):
        for seed in range(12):
            g=e.new_game(scenario(),seed)
            for i in range(g["scenario"]["max_turns"]):
                for s in e.SIDES:e.submit_orders(g,s,e.local_orders(g,s));e.commit(g,s)
                e.resolve_turn(g)
            self.assertEqual(g["phase"],"ended")

class OpponentTests(unittest.TestCase):
    def test_coordinates_friendly_pair_on_observed_objective(self):
        game = mini()
        game["scenario"]["turn_hours"] = 6
        game["units"]["R"]["q"] = 2
        game["units"]["B2"] = dict(game["units"]["B"], id="B2", q=0)
        e.update_intelligence(game)
        orders = e.local_orders(game, "blue")
        self.assertEqual([o["type"] for o in orders], ["attack", "attack"])
        self.assertEqual([o["attack_tick"] for o in orders], [10, 10])
        e.submit_orders(game, "blue", orders)

    def test_release_fresh_garrison_and_bypass_full_stack(self):
        game = mini()
        game["scenario"]["objectives"].append(dict(q=1, r=2, name="Road", points=10))
        game["units"]["B2"] = dict(game["units"]["B"], id="B2", fatigue=60)
        game["units"]["B3"] = dict(game["units"]["B"], id="B3", q=0)
        orders = {o["unit_id"]:o for o in e.local_orders(game, "blue")}
        self.assertEqual(orders["B2"]["type"], "defend")
        self.assertEqual(orders["B"]["target"], [2, 2])
        self.assertEqual(orders["B3"]["target"], [2, 2])
        self.assertNotIn([1, 2], orders["B3"]["path"])
        e.submit_orders(game, "blue", list(orders.values()))

    def test_counterattack_prefers_valuable_objective(self):
        game = mini()
        game["turn"] = 3
        game["scenario"]["turn_hours"] = 12
        game["scenario"]["objectives"].append(dict(q=1, r=1, name="Outpost", points=5))
        game["units"]["R"].update(q=2)
        game["units"]["R2"] = dict(game["units"]["R"], id="R2", q=1, r=1)
        game["units"]["B2"] = dict(game["units"]["B"], id="B2", q=3)
        e.update_intelligence(game)
        orders = e.local_orders(game, "blue")
        self.assertEqual(len(orders), 2)
        self.assertTrue(all(o["target"] == [2, 2] and o["attack_tick"] == 5 for o in orders))
        e.submit_orders(game, "blue", orders)

    def test_staff_moves_toward_distant_subordinates(self):
        game = mini()
        game["units"]["C"] = dict(game["units"]["B"], id="C", kind="corps", q=4, r=4)
        game["units"]["B"]["parent"] = "C"
        orders = e.local_orders(game, "blue")
        staff = next(o for o in orders if o["unit_id"] == "C")
        self.assertLess(e.distance(staff["target"], (1, 2)), e.distance((4, 4), (1, 2)))
        e.submit_orders(game, "blue", orders)

    def test_stale_report_triggers_probe_without_hidden_information(self):
        game = mini()
        game["units"]["R"]["q"] = 2
        e.update_intelligence(game)
        game["units"]["B"].update(q=0, r=0)
        e.update_intelligence(game)
        orders = e.local_orders(game, "blue")
        self.assertEqual(orders[0]["type"], "probe")
        game["units"]["R"].update(q=4, r=4, strength=8)
        e.update_intelligence(game)
        self.assertEqual(e.local_orders(game, "blue"), orders)


class IntelligenceTests(unittest.TestCase):
    def test_initial_observation_contains_no_opponent_units(self):
        g=e.new_game(scenario());obs=e.observation(g,"blue")
        self.assertTrue(all(u["side"]=="blue" for u in obs["units"]))
        self.assertNotIn("units",obs["scenario"])
        self.assertEqual(obs["contacts"],[])
    def test_contact_is_approximate_and_becomes_stale(self):
        g=mini();obs=e.observation(g,"blue");c=obs["contacts"][0]
        self.assertNotIn("strength",c);self.assertNotIn("order",c);self.assertNotEqual(c["contact_id"],"R")
        g["units"]["R"]["q"]=4;g["units"]["R"]["r"]=4
        e.update_intelligence(g);c=e.observation(g,"blue")["contacts"][0]
        self.assertFalse(c["current"]);self.assertEqual((c["q"],c["r"]),(3,2))
    def test_scout_reports_freeze_out_of_sight(self):
        game = mini()
        enemy = game["units"]["R"]
        enemy.update(q=2, strength=83)
        e.update_intelligence(game)
        self.assertEqual(e.observation(game, "blue")["contacts"][0]["strength_range"], [75, 100])
        order(game, "blue", "B", (2, 2), typ="probe")
        e.update_intelligence(game)
        contact = e.observation(game, "blue")["contacts"][0]
        self.assertEqual(contact["strength_range"], [80, 90])
        self.assertEqual(contact["confidence"], "high")
        enemy.update(q=4, r=4, strength=12)
        e.update_intelligence(game)
        self.assertEqual(e.observation(game, "blue")["contacts"][0],
                         dict(contact, current=False, position_checked=True, confidence="archived"))

    def test_contact_ages_across_turns_without_following_the_enemy(self):
        g = mini()
        g["scenario"]["turn_hours"] = 12
        g["tick"] = 23
        e.update_intelligence(g)
        seen = e.observation(g, "blue")["contacts"][0]
        self.assertEqual(seen["confidence"], "moderate")
        g["units"]["B"].update(q=0, r=0)
        g["units"]["R"].update(q=4, r=4, strength=10)
        g.update(turn=2, tick=0)
        e.update_intelligence(g)
        stale = e.observation(g, "blue")["contacts"][0]
        self.assertEqual(stale, dict(seen, current=False, age_minutes=30, confidence="low"))
        g["tick"] = 23
        g["replay"] = {side: [] for side in e.SIDES}
        e.record_frame(g)
        archived = g["replay"]["blue"][-1]["contacts"][0]
        self.assertEqual(archived, dict(stale, age_minutes=720, confidence="archived"))
        g["units"]["B"].update(q=3, r=4)
        e.update_intelligence(g)
        report = e.observation(g, "blue")
        self.assertEqual(report["contacts"][0]["contact_id"], seen["contact_id"])
        self.assertEqual(report["contacts"][0]["strength_range"], [0, 25])
        self.assertEqual(report["contacts"][0]["age_minutes"], 0)
        self.assertTrue(any("Sighted again" in event["message"] for event in report["events"]))
        self.assertEqual(archived["strength_range"], seen["strength_range"])

    def test_cavalry_extends_sight(self):
        game = mini()
        game["units"]["R"]["q"] = 4
        self.assertNotIn((4, 2), e.visibility(game, "blue"))
        game["units"]["B"]["kind"] = "cavalry"
        self.assertIn((4, 2), e.visibility(game, "blue"))

    def test_engaged_strength_is_aggregate_and_banded(self):
        game = mini()
        game["units"]["R2"] = dict(game["units"]["R"], id="R2", strength=61)
        e.start_contact(game, (2, 2), list(game["units"].values()))
        e.resolve_combat(game, random.Random(42))
        blue = e.observation(game, "blue")["battles"][-1]
        red = e.observation(game, "red")["battles"][-1]
        self.assertEqual(blue["enemy_strength"], [150, 175])
        self.assertEqual(red["enemy_strength"], [75, 100])
        self.assertNotIn("R2", json.dumps(blue))

    def test_hidden_event_not_exported(self):
        g=mini();e.event(g,["red"],"SECRET")
        self.assertNotIn("SECRET",json.dumps(e.observation(g,"blue")))
    def test_hidden_objective_owner_unknown(self):
        g=e.new_game(scenario());obs=e.observation(g,"blue")
        self.assertTrue(all(o["observed_owner"]=="unknown" for o in obs["objectives"]))

if __name__=="__main__":unittest.main()
