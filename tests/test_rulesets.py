import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from wargame import engine as e, rulesets
from wargame.server import ROOT, Session


class ProfileTests(unittest.TestCase):
    def test_scenario_overrides_and_raw_data(self):
        path = ROOT/"scenarios/danube.json"
        raw = json.loads(path.read_text())
        self.assertNotIn("rally",raw)
        game = e.new_game(raw)
        self.assertEqual(game,e.new_game(e.load_scenario(path)))
        self.assertTrue(game["scenario"]["rally"])
        self.assertEqual(game["scenario"]["command_delay_ticks"],3)
        self.assertNotIn("rally",raw)

    def test_legacy_and_profile_sessions(self):
        session = Session(scenario=ROOT/"scenarios/ulm.json")
        save = json.loads(json.dumps(session.game))
        save["scenario"].pop("ruleset")
        save["scenario"].pop("travel")
        save["scenario"].pop("logistics")
        save["scenario"].pop("crossing_guard")
        save["scenario"].pop("reserve_ticks")
        save["scenario"].pop("field_depot")
        save["scenario"].pop("road_use")
        save["scenario"].pop("couriers")
        save["scenario"].pop("scout_reports")
        save.pop("scout_mail")
        save.pop("depots")
        session.action("/api/load",dict(save=save,side="red"))
        self.assertNotIn("ruleset",session.game["scenario"])
        self.assertNotIn("ruleset", e.load_scenario(ROOT/"scenarios/veyr.json"))

    def test_another_profile_needs_no_engine_branch(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(rulesets,"ROOT",Path(folder)):
            path = Path(folder)/"fixture-v1.json"
            path.write_text('{"column_ticks":2,"endurance":false}')
            sc = e.load_scenario(ROOT/"scenarios/crossroads.json")
            sc["ruleset"] = "fixture-v1"
            game = e.new_game(sc)
            path.unlink()
            self.assertEqual(game["scenario"]["column_ticks"],2)
            self.assertTrue(e.validate_state(game))
            with self.assertRaises(e.RuleError):
                e.new_game(sc)

    def test_profiles_cannot_supply_a_deployment(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(rulesets,"ROOT",Path(folder)):
            (Path(folder)/"bad.json").write_text('{"units":[]}')
            with self.assertRaises(e.RuleError):
                rulesets.resolve({"ruleset":"bad"})
            with self.assertRaises(e.RuleError):
                rulesets.resolve({"ruleset":"../bad"})

    def test_independent_transport_profile_and_superseded_defaults(self):
        from tests.test_campaign import dated, resolve
        # Fictional slow columns. No inheritance from the installed period.
        rates = dict(road=30,mounted=25,crossing=40,plain=45,forest=50,hill=55,town=45,ford=60)
        travel = dict(minutes_per_km=rates,minimum_minutes_per_km=20,
                      forced_minutes_per_km=5,fatigue_minutes_per_km=5,cohesion_per_km=.1)
        freight = dict(capacity=dict(road=8,track=4,depot=20,crossing=5),
                       consumption=dict(march=3,rest=1,work=2,forced=4,battle=5),refill=2,
                       strength_per_load=100,load_factor=dict(infantry=1,cavalry=2),haul_km=50)
        sc = dated()
        sc.update(id="fixture",ruleset="slow-v2",hex_km=4,column_ticks=3,
                  roads=[[[x,7],[x+1,7]] for x in range(1,4)],
                  supply=dict(blue=[[1,7]],red=[[16,7]],range_km=24))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for src in rulesets.ROOT.glob("*.json"):
                (root/src.name).write_bytes(src.read_bytes())
            (root/"slow-v1.json").write_text(json.dumps(dict(travel=travel,logistics=freight,column_ticks=4)))
            (root/"slow-v2.json").write_text(json.dumps(dict(extends="slow-v1",column_ticks=5,
                travel=dict(travel,minutes_per_km=dict(rates,road=35)))))
            path = root/"map.json"
            path.write_text(json.dumps(sc))
            with patch.object(rulesets,"ROOT",root):
                session = Session(path)
                legacy = e.new_game(dict(sc,ruleset="slow-v1"))
                order = dict(unit_id="B-D1",type="march",target=[4,7])
                self.assertEqual(e.preview_route(session.game,"blue",order)["minutes"],420)
                self.assertEqual(e.preview_route(legacy,"blue",order)["minutes"],360)
                e.submit_orders(legacy,"blue",[order])
                e.submit_orders(session.game,"blue",[order])
                resolve(session.game)
                arrivals = [frame["tick"] for frame in session.game["replay"]["blue"]
                            if frame["units"][0]["q"] == 4]
                self.assertEqual(min(arrivals),14)
                resolve(legacy)
                self.assertEqual(legacy["replay"]["blue"][1]["units"][0]["freight"]["used"],3)
                (root/"slow-v1.json").unlink()
                result = session.action("/api/load",dict(save=json.loads(json.dumps(legacy))))
                self.assertEqual(result["scenario"]["column_ticks"],3)
                self.assertEqual(session.game,legacy)
                legacy["scenario"]["column_ticks"] = 4
                with self.assertRaises(e.RuleError):
                    session.action("/api/load",dict(save=legacy))

    def test_cycles_rejected_before_merge(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(rulesets,"ROOT",Path(folder)):
            for name,parent in (("a","b"),("b","a")):
                (Path(folder)/(name+".json")).write_text(json.dumps(dict(extends=parent)))
            with self.assertRaises(e.RuleError):
                rulesets.resolve({"ruleset":"a"})
