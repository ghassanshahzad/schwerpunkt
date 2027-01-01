"""Optional withdrawal off a map edge. Only explicit exit orders can score."""
from . import engine as rules


def available(scenario, side):
    return scenario.get("breakout", {}).get("side") == side


def gate(scenario, p):
    return next((road for road in scenario["breakout"]["exits"] if rules.pos(road) == p), None)


def check(game, unit, destination):
    sc = game["scenario"]
    if not available(sc, unit["side"]) or not rules.regular(unit) or not gate(sc, destination):
        raise rules.RuleError("Only friendly combat formations may leave by a designated exit road.")


def validate(game, tiles):
    sc = game["scenario"]
    escaped = game.get("escaped", {})
    if "breakout" not in sc:
        if escaped:
            raise rules.RuleError("Unexpected escaped formations.")
        return
    mission = sc["breakout"]
    exits = mission["exits"]
    if (mission["side"] not in rules.SIDES or type(mission["points"]) is not int
            or mission["points"] <= 0 or not isinstance(exits, list) or not exits):
        raise rules.RuleError("Invalid breakout mission.")
    length = mission.get("passage_ticks", 0)
    if type(length) is not int or length < 0:
        raise rules.RuleError("Invalid exit passage time.")
    seen = set()
    for road in exits:
        p = rules.point(rules.pos(road))
        if (not isinstance(road["name"], str) or not road["name"].strip() or p in seen
                or p not in tiles or tiles[p]["terrain"] not in rules.COST
                or all(n in tiles for n in rules.neighbors(p))):
            raise rules.RuleError("Each exit needs a distinct passable map edge hex and name.")
        seen.add(p)
    if (not isinstance(escaped, dict) or escaped.keys() & game["units"].keys()
            or escaped.keys() & game.get("reinforcements", {}).keys()):
        raise rules.RuleError("Invalid escaped roster.")
    for unit in escaped.values():
        check(game, unit, rules.pos(unit))
        if (not rules.alive(unit) or unit["order"] != rules.hold()
                or type(unit["exit_turn"]) is not int or not 1 <= unit["exit_turn"] <= game["turn"]
                or type(unit["exit_tick"]) is not int
                or not 1 <= unit["exit_tick"] <= sc["turn_hours"] * 60 // sc["tick_minutes"]):
            raise rules.RuleError("Invalid exit record.")


def dispatch(game, ready):
    """One column at a time per road. Combat interrupts work on the road."""
    if not ready:
        return
    length = game["scenario"]["breakout"].get("passage_ticks", 0)
    used = set()
    # Keep the current column at the head of the queue. Ties use movement order.
    for unit in sorted(ready, key=lambda u: (-u["order"].get("passage", 0), u["id"])):
        if rules.engagement_of(game, unit["id"]):
            continue
        position = rules.pos(unit)
        if length:
            if position in used:
                continue
            used.add(position)
            order = unit["order"]
            order["passage"] = order.get("passage", 0) + 1
            if order["passage"] < length:
                continue
        depart(game, unit)


def depart(game, unit):
    uid = unit["id"]
    road = gate(game["scenario"], rules.pos(unit))
    if unit.get("straggling"):
        missing = round(unit["strength"] * unit.pop("straggling") / 100, 2)
        unit["strength"] = round(unit["strength"] - missing, 2)
        rules.event(game, [unit["side"]], f'{unit["name"]} left {missing:g} strength behind on the road.',
                    "orders", rules.pos(unit))
    unit.pop("courier",None)
    unit.update(order=rules.hold(), exit_turn=game["turn"], exit_tick=game["tick"])
    game.setdefault("escaped", {})[uid] = game["units"].pop(uid)
    plan = game.get("plans", {}).get(unit["side"], {})
    if plan.get("reserve") == uid:
        plan["reserve"] = None
    rules.event(game, [unit["side"]],
                f'{unit["name"]} left via {road["name"]} · {unit["strength"]:g} strength saved.',
                "orders", rules.pos(unit))


def totals(game):
    side = game["scenario"]["breakout"]["side"]
    escaped = game.get("escaped", {}).values()
    saved = round(sum(u["strength"] for u in escaped), 2)
    maximum = sum(u["max_strength"] for collection in ("units", "reinforcements", "escaped")
                  for u in game.get(collection, {}).values() if u["side"] == side and rules.regular(u))
    return saved, maximum


def points(game, side):
    saved, maximum = totals(game)
    pool = game["scenario"]["breakout"]["points"]
    value = round(pool * saved / max(1, maximum), 1)
    return value if available(game["scenario"], side) else round(pool - value, 1)


def decided(game):
    """Stop only if the containing force has secured every remaining point."""
    mission = game["scenario"].get("breakout")
    if not mission:
        return False
    side = mission["side"]
    if any(rules.regular(u) and rules.alive(u) and u["side"] == side
           for roster in ("units", "reinforcements") for u in game.get(roster, {}).values()):
        return False
    return ("relief" not in game["scenario"] and all(
        game["control"].get(rules.objective_key(o)) == rules.enemy(side)
        for o in game["scenario"]["objectives"]))


def report(game, side):
    if not available(game["scenario"], side):
        return {}
    saved, maximum = totals(game)
    return {"evacuation": {"saved": saved, "maximum": maximum, "points": points(game, side),
                            "departures": [{k: u[k] for k in ("id", "name", "strength", "q", "r",
                                                              "exit_turn", "exit_tick")}
                                           for u in game.get("escaped", {}).values()]}}
