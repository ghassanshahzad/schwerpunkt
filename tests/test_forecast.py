import copy
import json
import unittest

from tests.test_logistics import corridor
from tests.test_travel import march_game
from wargame import engine as e,forecast
from wargame.server import Session


class ForecastTests(unittest.TestCase):
    def test_group_competition_and_no_change(self):
        g = corridor()
        g["scenario"]["endurance"] = True
        g["units"]["B"].update(q=2)
        g["units"]["C"].update(q=1)
        initial = copy.deepcopy(g)
        orders = [dict(unit_id=uid,type="march",target=[5,1]) for uid in "BC"]
        alone = forecast.group(g,"blue",orders[:1])[0]["sustainment"]
        self.assertEqual(alone["march"]["received"],5)
        session = Session()
        session.game = g
        paired = session.action("/api/preview-group",dict(side="blue",orders=orders))
        for row in paired:
            self.assertEqual(row["sustainment"]["march"]["received"],3)
            self.assertEqual(row["sustainment"]["battle"]["used"],9)
            self.assertEqual(row["forced_estimate"]["sustainment"]["forced"]["used"],7)
            self.assertEqual(row["sustainment"]["march"]["limit"],["crossing",[4,1]])
        self.assertEqual(g,initial)
        self.assertEqual(paired,json.loads(json.dumps(paired)))

    def test_hidden_enemy_position_cannot_change_preview(self):
        g = corridor()
        orders = [dict(unit_id="B",type="march",target=[7,1])]
        original = forecast.group(g,"blue",orders)
        g["units"]["R"].update(kind="infantry",q=0,r=1)
        e.update_intelligence(g, report=False)
        e.supply.Network(g).deliver(g,initial=True)
        self.assertFalse(g["units"]["B"]["in_supply"])
        self.assertEqual(original,forecast.group(g,"blue",orders))

    def test_invalid_and_duplicate_requests(self):
        g = corridor()
        order = dict(unit_id="B",type="march",target=[7,1])
        for packet in [None,[],[order,order],[dict(order,unit_id="R")],[dict(order,type="hold")]]:
            with self.assertRaises(e.RuleError):
                forecast.group(g,"blue",packet)

    def test_original_rules_and_no_pace_variant(self):
        g = march_game(4)
        order = dict(unit_id="B-D1",type="march",target=[3,7])
        result = forecast.group(g,"blue",[order])
        self.assertEqual(result,[e.preview_route(g,"blue",dict(order,compare_pace=True))])
