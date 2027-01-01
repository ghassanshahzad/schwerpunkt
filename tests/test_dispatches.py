"""Cross-check station selection against legal player orders and public intelligence."""
from collections import Counter
import copy
import unittest

from tests.test_danube import danube
from wargame import dispatches, engine as e


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.g = e.new_game(danube(),1805,doctrines={"blue":"forward"})
        self.view = e.observation(self.g,"blue")
        self.troops = [u for u in self.view["units"] if e.regular(u)]
        self.plan = self.g["plans"]["blue"]

    def columns(self, claimed=None, obstacles=()):
        return dispatches.columns(self.g,self.view,self.plan,self.troops,set(obstacles),
                                  Counter() if claimed is None else claimed)

    def test_pair_raid_and_interdiction_are_legal_orders(self):
        orders = self.columns()
        mission = self.view["scenario"]["relief"]
        post = mission["posts"][0]
        self.assertEqual(sum(o["target"]==post for o in orders.values()),2)
        self.assertEqual(sum(o["target"] in mission["posts"][2:] for o in orders.values()),1)
        guard = [o for o in orders.values() if o["target"] not in mission["posts"]]
        self.assertEqual(len(guard),1)
        self.assertLessEqual(e.distance(tuple(guard[0]["target"]),(3,10)),1)
        self.assertNotIn(post,guard[0]["path"])
        self.assertTrue(all("attack_tick" not in o for o in orders.values()))
        e.submit_orders(self.g,"blue",list(orders.values()))
        self.view = e.observation(self.g,"blue")
        self.troops = [u for u in self.view["units"] if e.regular(u)]
        self.assertEqual(self.columns(),dict.fromkeys(orders))

    def test_deadline_moves_and_expires(self):
        self.view["turn"] = 6
        # Troops remaining at the start line cannot make tomorrow's departure.
        self.assertFalse(any(o["target"]==[14,13] for o in self.columns().values()))
        self.g["units"]["F-Dup"].update(q=14,r=12)
        self.view = e.observation(self.g,"blue")
        self.view["turn"] = 6
        self.troops = [u for u in self.view["units"] if e.regular(u)]
        orders = self.columns()
        self.assertFalse(any(o["target"]==[3,9] for o in orders.values()))
        self.assertTrue(any(o["target"]==[14,13] for o in orders.values()))
        self.view["turn"] = 14
        self.assertEqual(self.columns(),{})

    def test_dont_overbook_or_force_unreachable_station(self):
        orders = self.columns(Counter({(3,9):1}))
        self.assertEqual(sum(o["target"]==[3,9] for o in orders.values()),1)
        orders = self.columns(obstacles=e.neighbors((3,9)))
        self.assertFalse(any(o["target"]==[3,9] for o in orders.values()))
        self.plan["phase"] = "resupply"
        self.assertEqual(self.columns(),{})

    def test_ignore_enemy_orders_and_hidden_strength(self):
        other = copy.deepcopy(self.g)
        other["units"]["A-Lou"].update(strength=42,supply=50)
        e.submit_orders(other,"red",[dict(unit_id="A-Lou",type="march",target=[3,10])])
        e.update_intelligence(other,report=False)
        self.assertEqual(self.view,e.observation(other,"blue"))
        self.assertEqual(e.local_orders(self.g,"blue"),e.local_orders(other,"blue"))
