"""Resolve trusted period defaults at scenario creation, never during a turn."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "rulesets"
OPTIONS = {"turn_hours", "tick_minutes", "early_end", "rally", "column_ticks",
           "endurance", "army_range", "corps_range", "command_delay_ticks",
           "control_delay_ticks", "cavalry_road_ticks", "travel", "logistics"}


def resolve(scenario):
    from .engine import RuleError
    if "ruleset" not in scenario:
        return scenario
    files = {p.stem:p for p in ROOT.glob("*.json")}
    key = scenario["ruleset"]
    chain = []
    merged = {}
    while True:
        if not isinstance(key, str) or key not in files or key in chain:
            raise RuleError("Unknown or circular ruleset.")
        chain.append(key)
        defaults = json.loads(files[key].read_text(encoding="utf-8"))
        if not isinstance(defaults, dict) or defaults.keys() - OPTIONS - {"extends"}:
            raise RuleError("Unexpected ruleset fields.")
        parent = defaults.pop("extends", None)
        merged = {**defaults, **merged}
        if parent is None:
            break
        key = parent
    return {**merged, **scenario}


def compatible(scenario, saved):
    """Accept only known earlier editions, with the original map and overrides."""
    from .engine import RuleError
    current = {k:v for k,v in scenario.items() if k != "units"}
    key = saved.get("ruleset")
    if key == current.get("ruleset"):
        return current
    source = current.get("ruleset")
    while source:
        profile = json.loads((ROOT / (source + ".json")).read_text(encoding="utf-8"))
        parent = profile.get("extends")
        if not parent:
            break
        # Edition additions are absent in the predecessor.
        for option in profile.keys() - {"extends"}:
            current.pop(option, None)
        current["ruleset"] = parent
        if parent == key:
            return resolve(current)
        source = parent
    if "ruleset" not in saved:
        current.pop("ruleset", None)
        return current
    raise RuleError("Incompatible ruleset.")
