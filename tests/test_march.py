import json
import unittest

from tests.test_engine import mini, order
from tests.test_campaign import resolve
from wargame import engine as e


def column():
    g = mini()
    g["units"]["R"].update(q=4, r=4)
    g["units"]["C"] = dict(g["units"]["B"], id="C", name="Rear division")
    g["scenario"].update(roads=[[[1,2],[2,2]],[[2,2],[3,2]]], column_ticks=5, turn_hours=2)
    return g


class ColumnTests(unittest.TestCase):
    def test_spacing_survives_turn_and_save_and_only_appears_in_friendly_reports(self):
        g = column()
        for uid in ("B","C"):
            order(g, "blue", uid, (3,2))
        resolve(g)
        self.assertEqual(e.pos(g["units"]["B"]), (2,2))
        self.assertEqual(e.pos(g["units"]["C"]), (1,2))
        self.assertEqual(g["units"]["C"]["order"]["column_wait"], 2)
        self.assertNotIn("column ahead", str(e.observation(g, "red")))
        self.assertNotIn("traffic", e.observation(g, "blue"))
        restored = json.loads(json.dumps(g))
        e.validate_state(restored)
        resolve(restored)
        resolve(g)
        self.assertEqual(g, restored)
        self.assertEqual(e.pos(g["units"]["C"]), (2,2))
        self.assertNotIn("column_wait", g["units"]["C"]["order"])
        self.assertEqual(sum("column ahead" in ev["message"] for ev in g["events"]), 1)

    def test_two_assaults_still_go_in_together(self):
        g = column()
        g["units"]["R"].update(q=2, r=2)
        for uid in ("B","C"):
            order(g, "blue", uid, (2,2), "attack")
        resolve(g)
        self.assertEqual(e.engagement_of(g, "B")["members"]["blue"], ["B","C"])
        self.assertFalse(g["traffic"])

    def test_opposite_directions_and_parallel_cross_country(self):
        g = column()
        g["units"]["C"]["q"] = 2
        order(g, "blue", "B", (2,2))
        order(g, "blue", "C", (1,2))
        resolve(g)
        self.assertEqual(len(g["traffic"]), 2)
        g = column()
        g["scenario"]["turn_hours"] = 3
        for uid in ("B","C"):
            order(g, "blue", uid, (1,1))
        resolve(g)
        self.assertEqual(len(e.occupancy(g)[(1,1)]), 2)

    def test_invalid_saved_traffic(self):
        g = column()
        for record in (["red",[1,2],[2,2],5], ["red",[1,2],[4,4],1]):
            g["traffic"] = [record]
            with self.assertRaises(e.RuleError):
                e.validate_state(g)
