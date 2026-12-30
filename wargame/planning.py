"""Draft two routes to a chosen hex without changing any formation's orders."""
from itertools import combinations

from . import engine as rules


def approach_plan(game, side, ids, destination, *, stage=False):
    """Search the six approaches for a pair with at least 120° separation."""
    target = rules.point(destination)
    tiles, roads = rules.maps(game)
    if target not in tiles or tiles[target]["terrain"] not in rules.COST:
        raise rules.RuleError("Select a passable target.")
    if side not in rules.SIDES or not isinstance(ids, list) or any(type(uid) is not str for uid in ids):
        raise rules.RuleError("Expected friendly formations.")
    if len(set(ids)) != len(ids):
        raise rules.RuleError("Select different formations.")
    if len(ids) < 2:
        raise rules.RuleError("Two ready formations are required.")
    own = {u["id"]: u for u in game["units"].values()
           if u["side"] == side and rules.regular(u) and rules.alive(u)}
    for uid in ids:
        if uid not in own:
            raise rules.RuleError("Select friendly infantry or cavalry.")
        if rules.engagement_of(game, uid) or rules.pos(own[uid]) == target:
            raise rules.RuleError("A formation is in contact or already on the target.")
    known = {rules.pos(c) for c in game["contacts"][side].values()
               if c["current"] and rules.regular(c)}
    avoided = known | rules.full_stacks(game, own[ids[0]])
    avoided.add(target)
    # Honour inbound manual orders when choosing the two staging locations.
    reserved = {tuple(u["order"]["target"]) for uid, u in own.items()
                if uid not in ids and u["order"]["target"]}
    routes = []
    for uid in ids:
        unit = own[uid]
        start = rules.pos(unit)
        for approach in rules.neighbors(target):
            if not rules.edge_cost(tiles, roads, approach, target):
                continue
            if approach != start and (approach in avoided or approach in reserved):
                continue
            try:
                path = rules.pathfind(game, start, approach, avoid=avoided, side=side)
            except rules.RuleError:
                continue
            if not stage:
                path.append(list(target))
            if path:
                order = dict(unit_id=uid, type="march" if stage else "attack",
                             target=path[-1], path=path)
            else:
                order = dict(unit_id=uid, type="hold")
            route = rules.preview_route(game, side, order)
            # Estimate only delays from currently observed formations.
            # The ordinary preview remains a clear-passage estimate.
            previous = start
            delay = 0
            for step in path:
                dest = tuple(step)
                if dest not in known and any(rules.distance(p, previous) == rules.distance(p, dest) == 1
                                             for p in known):
                    delay += game["scenario"].get("control_delay_ticks", 1)
                previous = dest
            route["control_minutes"] = delay * game["scenario"]["tick_minutes"]
            route["minutes"] += route["control_minutes"]
            routes.append(dict(name=unit["name"], order=order, approach=list(approach), **route))

    def rank(pair):
        times = [row["minutes"] for row in pair]
        shared = len(set(map(tuple, pair[0]["path"])) & set(map(tuple, pair[1]["path"])))
        readiness = sum(own[row["order"]["unit_id"]]["cohesion"] -
                        own[row["order"]["unit_id"]]["fatigue"] for row in pair)
        return max(times), shared, sum(times), -readiness

    pairs = ((a, b) for a, b in combinations(routes, 2)
             if a["order"]["unit_id"] != b["order"]["unit_id"]
             and rules.distance(a["approach"], b["approach"]) == 2)
    best = min(pairs, key=rank, default=None)
    if best is None:
        raise rules.RuleError("No two separated approaches are available around known obstacles.")
    latest = max(row["minutes"] for row in best)
    if not stage:
        if latest > game["scenario"]["turn_hours"] * 60:
            raise rules.RuleError("The earliest flank attack is beyond this turn. Stage first.")
        for row in best:
            row["order"]["attack_tick"] = latest // game["scenario"]["tick_minutes"]
    return {"turn":game["turn"], "proposals":list(best), "minutes":latest, "notes":[]}
