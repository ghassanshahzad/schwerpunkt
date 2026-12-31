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
