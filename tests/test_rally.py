import copy
import json
import random
import unittest

from wargame import engine as e, rally
from tests.test_engine import mini, order
from tests.test_campaign import resolve


def fight(cover=False):
    g = mini()
    g["scenario"]["rally"] = True
    defender = g["units"]["R"]
    defender.update(q=2, r=2, cohesion=23)
    g["units"]["H"] = dict(g["units"]["B"], id="H", name="Horse", kind="cavalry", q=2, r=1)
    e.submit_orders(g,"blue",[dict(unit_id="H",type="pursue")])
    if cover:
        g["units"]["S"] = dict(defender, id="S", q=3, r=2, name="Reserve", cohesion=75)
    e.update_intelligence(g, report=False)
    e.start_contact(g,(2,2),[defender,g["units"]["B"]])
    return g


class RallyTests(unittest.TestCase):
    def test_reserve_covers_retreat_without_becoming_engaged(self):
        g = fight(True)
        e.resolve_combat(g,random.Random(1))
        red, horse = g["units"]["R"], g["units"]["H"]
        self.assertEqual(red["condition"],"disordered")
        self.assertGreater(red["strength"],95)
        self.assertEqual(horse["order"]["type"],"pursue")
        self.assertIsNone(e.engagement_of(g,"S"))
        self.assertNotEqual(e.pos(red),(2,2))
        with self.assertRaises(e.RuleError):
            order(g,"red","R",(2,2),"attack")
        order(g,"red","R",(2,2),"withdraw")

    def test_fresh_horse_pursues_once_and_no_private_data_leaks(self):
        g = fight()
        e.resolve_combat(g,random.Random(1))
        red, horse = g["units"]["R"],g["units"]["H"]
        self.assertEqual(red["condition"],"shattered")
        self.assertLess(red["strength"],85)
        self.assertEqual(horse["order"],e.hold())
        self.assertEqual(horse["fatigue"],12)
        e.update_intelligence(g)
        view=e.observation(g,"blue")
        self.assertTrue(any(c.get("retreating") for c in view["contacts"]))
        self.assertNotIn("shattered",str(view["contacts"]))
        self.assertNotIn("stragglers",str(view["events"]))
        self.assertNotIn("R", [u["id"] for u in view["units"]])
        for kind in ("withdraw","defend","attack","march"):
            with self.assertRaises(e.RuleError):
                e.submit_orders(g,"red",[dict(unit_id="R",type=kind,target=[2,2])])
        self.assertFalse(rally.projects(red))
        self.assertTrue(e.validate_state(json.loads(json.dumps(g))))
        e.retreat(g,red,e.pos(red))
        self.assertEqual(red["condition"],"surrendered")
        self.assertFalse(e.alive(red))
        self.assertTrue(any(evt["message"]=="Enemy troops surrendered." for evt in g["events"]))

    def test_nonparticipant_and_tired_horse_cannot_react(self):
        for field, value in (("fatigue",61),("cohesion",49),("cooldown",2),("kind","infantry")):
            g=fight()
            g["units"]["H"][field]=value
            with self.assertRaises(e.RuleError):
                e.submit_orders(g,"blue",[dict(unit_id="H",type="pursue")])
            e.resolve_combat(g,random.Random(1))
            self.assertEqual(g["units"]["R"]["condition"],"disordered")
        g=fight()
        for t in g["scenario"]["tiles"]:
            t["terrain"]="forest"
        e.resolve_combat(g,random.Random(1))
        self.assertEqual(g["units"]["R"]["condition"],"disordered")

    def test_recovery_needs_support_for_shattered_and_keeps_manual_orders(self):
        g=fight()
        e.resolve_combat(g,random.Random(1))
        red=g["units"]["R"]
        old=e.pos(red)
        restored=json.loads(json.dumps(g))
        resolve(g)
        resolve(restored)
        self.assertEqual(g,restored)
        self.assertEqual(red["flight"]["ticks"],1)
        resolve(g)
        self.assertNotIn("flight",red)
        self.assertNotEqual(old,e.pos(red))
        red.update(cohesion=50,morale=50,cooldown=0)
        resolve(g)
        self.assertEqual(red["condition"],"shattered")
        g["units"]["HQ"] = dict(id="HQ",name="Staff",q=red["q"],r=red["r"],kind="army",
                                side="red",strength=20,max_strength=20,morale=75,experience=60,
                                cohesion=75,cooldown=0,fatigue=0,order=e.hold())
        resolve(g)
        self.assertNotIn("condition",red)
        order(g,"red","R",(2,2),"attack")

    def test_no_escape_surrender_and_involuntary_movement_cannot_take_flag(self):
        game=fight()
        for tile in game["scenario"]["tiles"]:
            if e.pos(tile) not in ((2,2),(1,2),(2,1)):
                tile["terrain"]="river"
        e.resolve_combat(game,random.Random(1))
        self.assertEqual(game["units"]["R"]["condition"],"surrendered")
        game=fight()
        e.resolve_combat(game,random.Random(1))
        red=game["units"]["R"]
        goal=game["scenario"]["objectives"][0]
        game["control"].clear()
        goal.update(q=red["q"],r=red["r"])
        e.update_control(game)
        self.assertIsNone(e.owner(game,goal,e.occupancy(game)))
        with self.assertRaises(e.RuleError):
            invalid=copy.deepcopy(game)
            invalid["units"]["R"]["condition"]="ready"
            e.validate_state(invalid)

    def test_repeated_defeat_while_cut_off_and_effect_of_resupply(self):
        for restored in (True,False):
            g=fight()
            red=g["units"]["R"]
            red["in_supply"]=False
            g["units"]["H"]["order"]=e.hold()
            e.resolve_combat(g,random.Random(1))
            self.assertTrue(red["cut_off_defeat"])
            red.pop("condition")
            if restored:
                g["scenario"]["supply"]=dict(blue=[[0,0]],red=[list(e.pos(red))],range_ticks=20)
                e.supply.Network(g).deliver(g)
                self.assertNotIn("cut_off_defeat",red)
            e.retreat(g,red,e.pos(red))
            self.assertEqual(e.alive(red),restored)

    def test_legacy_maps_do_not_implement_reserve_order(self):
        g=mini()
        g["units"]["B"]["kind"]="cavalry"
        self.assertNotIn("pursue",e.observation(g,"blue")["rules"]["order_types"])
        with self.assertRaises(e.RuleError):
            e.submit_orders(g,"blue",[dict(unit_id="B",type="pursue")])
