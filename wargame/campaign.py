"""Optional dated turns and staggered arrivals. Independent of scenario names."""
from datetime import datetime, timedelta
from math import ceil

from . import engine as rules


def validate(game):
    scenario = game["scenario"]
    if "start" in scenario:
        try:
            start = datetime.fromisoformat(scenario["start"])
        except (TypeError, ValueError) as exc:
            raise rules.RuleError("Invalid local campaign start date.") from exc
        if (start.tzinfo or start.hour not in (6, 18) or start.minute or start.second or start.microsecond
                or scenario["turn_hours"] != 12 or scenario["tick_minutes"] != 30):
            raise rules.RuleError("Dated operations start at 06:00 or 18:00 with 12-hour turns and 30-minute ticks.")
    pending = game.get("reinforcements", {})
    if not isinstance(pending, dict) or pending.keys() & game["units"].keys():
        raise rules.RuleError("Invalid reinforcement roster.")
    for unit in pending.values():
        due = unit["arrival_turn"]
        if (type(due) is not int or not 2 <= due <= scenario["max_turns"]
                or unit["order"]["type"] != "hold" or not rules.alive(unit)):
            raise rules.RuleError("Invalid scheduled formation.")


def night(game):
    start = game["scenario"].get("start")
    return bool(start) and (datetime.fromisoformat(start).hour == 18) == (game["turn"] % 2 == 1)


def elapsed(game, work, delay=0):
    """Translate normal travel ticks to elapsed ticks, including future changes of light."""
    if "start" not in game["scenario"]:
        return delay + work
    dark = night(game)
    ticks = delay
    while work > 0:
        is_night = dark != bool((ticks // 24) % 2)
        # Any fractional remainder at dawn still takes a full interval.
        remaining = 24 - ticks % 24
        needed = work * (2 if is_night else 1)
        if needed <= remaining:
            return ticks + ceil(needed)
        work = ceil(work - remaining / (2 if is_night else 1))
        ticks += remaining
    return ticks


def report(game, side):
    sc = game["scenario"]
    result = {}
    if "start" in sc:
        start = datetime.fromisoformat(sc["start"])
        instant = start + timedelta(hours=12 * (game["turn"] - 1), minutes=30 * game["tick"])
        result["clock"] = {"local": instant.isoformat(timespec="minutes"), "night": night(game)}
    if "reinforcements" in game:
        result["arrivals"] = [
            {k: u[k] for k in ("id", "name", "q", "r", "arrival_turn", "kind")}
            for u in game["reinforcements"].values() if u["side"] == side
        ]
    return result


def enter(game):
    """Retry delayed entries at each planning boundary, checking the current board."""
    pending = game.get("reinforcements", {})
    changed = False
    for uid in sorted(pending, key=lambda uid: (pending[uid]["arrival_turn"], uid)):
        unit = pending[uid]
        if unit["arrival_turn"] > game["turn"]:
            continue
        p = rules.pos(unit)
        if (not rules.can_enter(game, unit, p)
                or any(tuple(e["hex"]) == p for e in game["engagements"].values())):
            rules.event(game, [unit["side"]], f'{unit["name"]} delayed at the entry road.', "orders", p)
            continue
        game["units"][uid] = pending.pop(uid)
        changed = True
        rules.event(game, [unit["side"]], f'{unit["name"]} arrived at {p[0]},{p[1]}.', "orders", p)
    return changed
