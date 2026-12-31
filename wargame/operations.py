"""Operational planning from one commander's filtered picture of the map."""
import random
from itertools import combinations

from . import engine as rules

DOCTRINES = ("forward", "depth", "interior", "offensive")


def doctrine(seed, side):
    # Keep doctrine draws separate from combat rolls.
    return random.Random(f"{seed}:{side}:doctrine").choice(DOCTRINES)


def believed_owner(goal):
    if goal["observed_owner"] == "unknown":
        return goal.get("last_owner")
    return goal["observed_owner"]


def advance_plan(view, previous, style):
    """Keep an axis until captured or stalled. Never inspect the other side's plan."""
    side = view["side"]
    turn = view["turn"]
    goals = view["objectives"]
    units = [u for u in view["units"] if rules.alive(u) and rules.regular(u)]
    held = [rules.pos(o) for o in goals if believed_owner(o) == side]
    contacts = [rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)]
    plan = {"doctrine": style, "held": [list(p) for p in held], "turn": turn,
            "reserve": None, "focus": None, "phase": "advance"}
    if not goals or not units:
        return plan

    def danger(p):
        return sum(rules.distance(c, p) <= 2 for c in contacts)

    def reach(p):
        return min(rules.distance(rules.pos(u), p) for u in units)

    def centrality(p):
        return sum(rules.distance(p, rules.pos(o)) for o in goals)

    old = previous.get("focus")
    old_held = {tuple(p) for p in previous.get("held", [])}
    lost = old_held.difference(held)
    seized = old and tuple(old) in held and tuple(old) not in old_held
    threatened = [p for p in held if danger(p)]
    # Two separated enemy approaches or a lone formation need support.
    exposed = set()
    for p in threatened:
        nearby = [c for c in contacts if rules.distance(c, p) <= 2]
        support = sum(rules.distance(rules.pos(u), p) <= 2 for u in units)
        if len(nearby) >= support or any(rules.distance(a, b) >= 3 for a, b in combinations(nearby, 2)):
            exposed.add(p)
    recovery = previous.get("phase") == "counterattack" and old and tuple(old) not in held
    if recovery and turn - previous["since"] < 2:
        lost.add(tuple(old))
    # Protect a winning line against observed pressure. A newly lost
    # outpost should not automatically pull a garrison out of a key town.
    value = {rules.pos(o): o["points"] for o in goals}
    majority = sum(value.values()) / 2
    defended = sum(value[p] for p in held)
    essential = [p for p in threatened if defended - value[p] <= majority]
    if (defended > majority and len(held) < len(goals) and essential
            and (style in ("depth", "interior") or any(p in exposed for p in essential))):
        plan["phase"] = "relieve"
        plan["protect"] = [list(p) for p in essential]
        exposed = set(essential)
        lost.clear()
    elif lost:
        plan["phase"] = "counterattack"
    elif seized:
        plan["phase"] = "exploit"
    elif exposed and style != "offensive":
        plan["phase"] = "relieve"
    elif len(held) == len(goals):
        plan["phase"] = "secure"

    def rank(goal):
        p = rules.pos(goal)
        value = goal["points"]
        if style == "forward":
            score = 12 * danger(p) - 3 * reach(p) + value / 4
        elif style == "depth":
            score = value - 2 * danger(p) - reach(p)
        elif style == "interior":
            score = value / 2 - 2 * centrality(p) + 6 * danger(p)
        else:
            score = value - 2 * reach(p) + 5 * danger(p)
        if plan["phase"] == "exploit":
            score -= 4 * rules.distance(p, tuple(old))
        elif old == list(p) and turn - previous["since"] < 3:
            score += 25
        return score, value, p

    candidates = [o for o in goals if rules.pos(o) not in held] or goals
    if lost:
        candidates = [o for o in goals if rules.pos(o) in lost] or candidates
    elif plan["phase"] == "relieve":
        candidates = [o for o in goals if rules.pos(o) in exposed]
    focus = rules.pos(max(candidates, key=rank))
    # Only respond to reported raiders. A failed delivery does not identify
    # the hidden hex responsible for the interruption.
    sources = view["scenario"].get("supply", {}).get(side, [])
    at_risk = [tuple(p) for p in sources if danger(p)]
    if at_risk and turn < view["scenario"]["max_turns"]:
        focus = max(at_risk, key=lambda p: (p in contacts, danger(p)))
        plan["phase"] = "resupply"
        plan.pop("protect", None)
    plan["focus"] = list(focus)
    plan["since"] = previous["since"] if old == list(focus) else turn
    # An army with only a screen left cannot afford a reserve.
    keep_back = (len(units) >= 4 and style in ("depth", "interior")
                 and plan["phase"] in ("advance", "secure")
                 and turn < view["scenario"]["max_turns"] - 1)
    if keep_back:
        eligible = [u for u in units if not u["engaged"] and rules.pos(u) not in held
                    and u.get("in_supply", True)
                    and u["cohesion"] >= 50 and u["fatigue"] < 70]
        if eligible:
            reserve = max(eligible, key=lambda u: (
                u["id"] == previous.get("reserve"), u["kind"] == "infantry",
                u["strength"] + u["cohesion"] - u["fatigue"] - centrality(rules.pos(u))
                - 20 * danger(rules.pos(u))))
            plan["reserve"] = reserve["id"]
    return plan


def rejoin_order(game, view, unit, obstacles):
    """Fall back toward a known delivery route without inspecting the true network."""
    start = rules.pos(unit)
    routes = {tuple(p) for u in view["units"] for p in u.get("supply_route", [])}
    routes.update(tuple(p) for p in view["scenario"]["supply"][view["side"]])
    for dest in sorted(routes - obstacles - {start}, key=lambda p: (rules.distance(start, p), p)):
        try:
            path = rules.pathfind(game, start, dest, avoid=obstacles, unit=unit)
        except rules.RuleError:
            continue
        return {"unit_id": unit["id"], "type": "march", "stance": "cautious",
                "target": list(dest), "path": path}
    return {"unit_id": unit["id"], "type": "hold"}


def reserve_order(game, view, unit, plan):
    """Move the reserve toward a support position without occupying a crossing."""
    start = rules.pos(unit)
    objectives = [rules.pos(o) for o in view["objectives"]]
    threats = [rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)]
    occupied = {rules.pos(u) for u in view["units"] if rules.alive(u) and rules.regular(u)}
    tiles, roads = rules.maps(game)
    if plan["doctrine"] == "interior" and plan["reserve"] == unit["id"]:
        # Stage by road between the objectives needed to keep a majority.
        # Consider the time to both wings, not just the next step.
        total = sum(o["points"] for o in view["objectives"])
        covered, line = 0, []
        for goal in sorted(view["objectives"], key=lambda o: -o["points"]):
            if believed_owner(goal) == view["side"]:
                covered += goal["points"]
                line.append(rules.pos(goal))
            if covered > total / 2:
                break
        if covered > total / 2 and len(line) > 1:
            road_hexes = {p for road in roads for p in road}
            unsafe = {q for p in threats for q in (p, *rules.neighbors(p))}
            staging = road_hexes - unsafe - occupied - set(objectives)
            def support(p):
                distances = [rules.distance(p, wing) for wing in line]
                return max(distances), sum(distances), rules.distance(start, p), p

            for dest in sorted(staging | {start}, key=support):
                if dest == start:
                    if start not in unsafe:
                        return {"unit_id": unit["id"], "type": "hold"}
                    continue
                try:
                    path = rules.pathfind(game, start, dest, avoid=unsafe, unit=unit)
                except rules.RuleError:
                    continue
                return {"unit_id": unit["id"], "type": "march", "target": list(dest), "path": path}

    candidates = [p for p in rules.neighbors(start)
                  if p not in occupied and p not in objectives and rules.edge_cost(tiles, roads, start, p)]

    def rank(p):
        exposed = any(rules.distance(p, c) <= 1 for c in threats)
        if plan["doctrine"] == "interior":
            cost = sum(rules.distance(p, o) for o in objectives)
        else:
            cost = abs(rules.distance(p, tuple(plan["focus"])) - 2)
        return exposed, cost, rules.distance(start, p), p

    dest = min([start, *candidates], key=rank)
    if dest == start:
        return {"unit_id":unit["id"], "type":"hold"}
    return {"unit_id":unit["id"], "type":"march", "target":list(dest)}

def flank_route(game, first, second, target, obstacles, routes, horizon):
    """Try an unoccupied approach if a frontal assault can wait up to two hours."""
    def route_for(unit):
        return routes[unit["id"], target]

    direct = max(route_for(u)["minutes"] for u in (first, second))
    if rules.distance(route_for(first)["approach"], route_for(second)["approach"]) == 2:
        return
    best = None
    for mover, partner in ((first, second), (second, first)):
        for approach in rules.neighbors(target):
            if approach in obstacles or rules.distance(approach, route_for(partner)["approach"]) != 2:
                continue
            try:
                path = rules.pathfind(game, rules.pos(mover), approach, avoid=obstacles | {target}, unit=mover)
                order = {"unit_id":mover["id"], "type":"attack", "path":path + [list(target)],
                         "target":list(target)}
                alternative = rules.preview_route(game, mover["side"], order)
            except rules.RuleError:
                continue
            if alternative["minutes"] > min(direct + 120, horizon):
                continue
            if best is None or alternative["minutes"] < best[1]["minutes"]:
                alternative["approach"] = approach
                best = mover["id"], alternative
    if best:
        routes[best[0], target] = best[1]


def unopposed_orders(game, view, units, goals, held, obstacles):
    """Use a nearby detachment to take visibly empty ground at low cost."""
    orders = {}
    for goal in sorted(goals, key=lambda o: -o["points"]):
        if goal.get("garrisoned") is not False:
            continue
        target = rules.pos(goal)
        if any(u["order"]["target"] == list(target) for u in units):
            continue
        choices = []
        for unit in units:
            start = rules.pos(unit)
            if unit["id"] in orders or unit["engaged"] or start in held:
                continue
            if rules.distance(start, target) > 2 or unit["cooldown"]:
                continue
            try:
                path = rules.pathfind(game, start, target, avoid=obstacles, unit=unit)
            except rules.RuleError:
                continue
            if len(path) > 2:
                continue
            order = dict(unit_id=unit["id"], type="march", target=list(target), path=path)
            route = rules.preview_route(game, view["side"], order)
            if route["minutes"] > view["scenario"]["turn_hours"] * 60:
                continue
            choices.append((route["minutes"], -unit["cohesion"], unit["id"], order))
        if choices:
            _, _, uid, order = min(choices)
            orders[uid] = order
    return orders


def corridor_gap(game, view, mission):
    """Find the first known break on the shortest road to a cut-off receiver."""
    side = view["side"]
    target = tuple(mission["target"])
    receivers = [u for u in view["units"] if rules.regular(u) and rules.alive(u)
                 and rules.pos(u) == target]
    if not receivers or any(u.get("in_supply") for u in receivers):
        return None
    contacts = {rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)}
    screened = {rules.pos(u) for u in view["units"] if rules.regular(u) and rules.alive(u)}
    config = view["scenario"]["supply"]
    tiles, roads = rules.maps(game)
    routes = []
    for source in config[side]:
        try:
            path = [tuple(source), *map(tuple, rules.pathfind(game, tuple(source), target, side=side))]
        except rules.RuleError:
            continue
        cost = sum(rules.edge_cost(tiles, roads, a, b) for a, b in zip(path, path[1:]))
        if cost <= rules.supply.range_limit(game):
            routes.append((cost, path))
    if not routes:
        return None
    path = min(routes)[1]
    for index, p in enumerate(path):
        if p in screened:
            continue
        if p in contacts:
            return p
        if any(c in contacts for c in rules.neighbors(p)):
            # If the column must fight a known roadblock one step further
            # on, engage it. Otherwise screen this hex with a friendly unit.
            return path[index + 1] if path[index + 1] in contacts else p
    # No reported obstacle. Send a formation ahead along the route.
    visible = set(map(tuple, view["visible_hexes"]))
    return next((p for p in path if p not in visible), None)

def weigh_depots(view):
    """Value the imminent train and the next distinct station in the AI's private copy."""
    mission = view["scenario"]["relief"]
    if "posts" not in mission:
        return
    due = [tuple(p) for t, p in zip(mission["turns"], mission["posts"]) if t >= view["turn"]]
    for place in view["objectives"]:
        p = rules.pos(place)
        if p in due:
            place["points"] += mission["points"] * (3 if p == due[0] else 1)
