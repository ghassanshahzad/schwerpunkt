"""Optional campaign march rules. Only friendly columns share a road queue."""
from . import engine as rules


def validate(game, roads):
    gap = game["scenario"].get("column_ticks", 0)
    if type(gap) is not int or gap < 0:
        raise rules.RuleError("Invalid column interval.")
    records = game.get("traffic", [])
    if not isinstance(records, list):
        raise rules.RuleError("Invalid road traffic.")
    seen = set()
    for record in records:
        if not isinstance(record, list) or len(record) != 4:
            raise rules.RuleError("Invalid traffic record.")
        side, a, b, ticks = record
        a, b = rules.point(a), rules.point(b)
        if (side not in rules.SIDES or frozenset((a, b)) not in roads
                or (side, a, b) in seen or type(ticks) is not int or not 0 < ticks < gap):
            raise rules.RuleError("Invalid road interval.")
        seen.add((side, a, b))
    for unit in game["units"].values():
        wait = unit["order"].get("column_wait", 0)
        if type(wait) is not int or wait < 0 or (wait and not gap):
            raise rules.RuleError("Invalid column wait.")


def edge(unit, dest, roads):
    order = unit["order"]
    if (not rules.regular(unit) or (order["type"] in ("attack", "probe") and len(order["path"]) == 1)
            or frozenset((rules.pos(unit), dest)) not in roads):
        return None
    return unit["side"], rules.pos(unit), dest


def release(game, roads, arrivals):
    """Admit the longest-waiting column, then break ties by formation ID.

    Run before contact. Actual advances alone reserve the route for future
    ticks, so a unit stopped in battle never leaves a fictitious tail.
    """
    if game["scenario"].get("column_ticks", 0) < 2:
        return
    busy = {(side, tuple(a), tuple(b)) for side, a, b, _ in game.get("traffic", [])}
    game["traffic"] = [[side, a, b, left - 1] for side, a, b, left in game.get("traffic", []) if left > 1]
    for dest, incoming in arrivals.items():
        incoming.sort(key=lambda u: (-u["order"].get("column_wait", 0), u["id"]))
        admitted = []
        for unit in incoming:
            key = edge(unit, dest, roads)
            if key and key in busy:
                order = unit["order"]
                if not order.get("column_wait"):
                    rules.event(game, [unit["side"]], f'{unit["name"]} waiting for the column ahead at '
                                f'{dest[0]},{dest[1]}.', "movement", rules.pos(unit))
                order["column_wait"] = order.get("column_wait", 0) + 1
            else:
                admitted.append(unit)
                if key:
                    busy.add(key)
        arrivals[dest] = admitted


def moved(game, unit, dest, roads):
    gap = game["scenario"].get("column_ticks", 0)
    if gap < 2:
        return
    key = edge(unit, dest, roads)
    if key:
        game["traffic"].append([unit["side"], list(rules.pos(unit)), list(dest), gap - 1])
    unit["order"].pop("column_wait", None)
