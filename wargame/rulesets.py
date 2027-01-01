"""Resolve trusted period defaults at scenario creation, never during a turn."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "rulesets"
OPTIONS = {"turn_hours", "tick_minutes", "early_end", "rally", "column_ticks",
           "endurance", "army_range", "corps_range", "command_delay_ticks",
           "control_delay_ticks", "cavalry_road_ticks", "travel", "logistics", "crossing_guard", "reserve_ticks", "field_depot", "road_use", "couriers", "scout_reports"}


def editions(scenario):
    """Expand oldest first, applying original scenario overrides to every edition."""
    from .engine import RuleError
    if "ruleset" not in scenario:
        return {None:scenario}
    files = {p.stem:p for p in ROOT.glob("*.json")}
    key = scenario["ruleset"]
    chain = {}
    while True:
        if not isinstance(key,str) or key not in files or key in chain:
            raise RuleError("Unknown or circular ruleset.")
        defaults = json.loads(files[key].read_text(encoding="utf-8"))
        if not isinstance(defaults,dict) or defaults.keys() - OPTIONS - {"extends"}:
            raise RuleError("Unexpected ruleset fields.")
        chain[key] = defaults
        if "extends" not in defaults:
            break
        key = defaults.pop("extends")
    versions = {}
    merged = {}
    for name,defaults in reversed(chain.items()):
        merged.update(defaults)
        versions[name] = {**merged, **scenario, "ruleset":name}
    # Before versioning, the original edition was embedded directly in the map.
    versions[None] = {k:v for k,v in versions[key].items() if k != "ruleset"}
    return versions


def resolve(scenario):
    return editions(scenario)[scenario.get("ruleset")]


def compatible(versions, saved):
    """Use only the installed map's ancestry. Save data cannot select a file."""
    from .engine import RuleError
    key = saved.get("ruleset")
    if ("ruleset" in saved and not isinstance(key,str)) or key not in versions:
        raise RuleError("Incompatible ruleset.")
    return {k:v for k,v in versions[key].items() if k != "units"}
