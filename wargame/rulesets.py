"""Resolve trusted period defaults at scenario creation, never during a turn."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "rulesets"
OPTIONS = {"turn_hours", "tick_minutes", "early_end", "rally", "column_ticks",
           "endurance", "army_range", "corps_range", "command_delay_ticks",
           "control_delay_ticks", "cavalry_road_ticks"}


def resolve(scenario):
    from .engine import RuleError
    if "ruleset" not in scenario:
        return scenario
    key = scenario["ruleset"]
    files = {p.stem:p for p in ROOT.glob("*.json")}
    if not isinstance(key, str) or key not in files:
        raise RuleError("Unknown ruleset.")
    defaults = json.loads(files[key].read_text(encoding="utf-8"))
    if not isinstance(defaults, dict) or defaults.keys() - OPTIONS:
        raise RuleError("Unexpected ruleset fields.")
    return {**defaults, **scenario}
