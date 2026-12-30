"""Detach columns for a breakout or interception from a commander's reports."""
from collections import Counter

from . import engine as rules


def assignments(game, view, plan):
    """Reserve these units before assigning territorial orders. None continues a march."""
    mission = view["scenario"].get("breakout")
    if not mission:
        return {}
    troops = [u for u in view["units"] if rules.regular(u) and rules.alive(u)]
    active = [u for u in troops if not u["engaged"]]
    targets = [rules.pos(road) for road in mission["exits"]]
    contacts = {rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)}
    full = {p for p, n in Counter(map(rules.pos, troops)).items() if n >= rules.STACK_LIMIT}
    tiles, roads = rules.maps(game)
    repairs = rules.bridges.repairs(game, view["side"])

    def route(unit, target, bypass=()):
        origin = rules.pos(unit)
        if origin == target:
            return 0, []
        options = [contacts | full, contacts, set()]
        if bypass:
            options.insert(0, contacts | full | bypass)
        for avoid in options:
            try:
                path = rules.pathfind(game, origin, target, avoid=avoid, unit=unit)
            except rules.RuleError:
                continue
            steps = [origin, *map(tuple, path)]
            road = rules.road_ticks(game, unit)
            cost = sum(rules.edge_cost(tiles, roads, a, b, road) for a, b in zip(steps, steps[1:]))
            return cost + unit["command_delay"] + sum(repairs.get(p, 0) for p in steps[1:]), path
        return None

    assigned = {}
    style = plan["doctrine"]
    schedule = view["scenario"].get("relief", {})
    wagons = schedule.get("kind") == "train" and view["turn"] <= schedule["turns"][-1]
    if mission["side"] == view["side"]:
        # Keep a rear guard in the main position while the columns form.
        main = max(view["objectives"], key=lambda o: o["points"], default=None)
        guard_turns = {"forward": 0, "interior": 1, "depth": 3, "offensive": 0}
        if wagons:
            main = next(o for o in view["objectives"] if list(rules.pos(o)) == schedule["target"])
            guard_turns.update(interior=1, depth=1, offensive=schedule["turns"][-1])
        if main and view["turn"] <= guard_turns[style] and len(troops) > 2:
            garrison = [u for u in active if rules.pos(u) == rules.pos(main)]
            if garrison:
                guard = min(garrison, key=lambda u: u["strength"])
                assigned[guard["id"]] = dict(unit_id=guard["id"], type="defend")
        # When an observed pursuer is on the far bank, let the rear guard
        # delay the crossing, provided the escape columns do not need it.
        if (style == "depth" or (wagons and style == "offensive")) and view["turn"] <= guard_turns[style]:
            for bridge in view.get("crossings", []):
                p = rules.pos(bridge)
                if not bridge["current"] or bridge["remaining"] or p in contacts:
                    continue
                if any(rules.pos(u) == p or list(p) in u["order"]["path"] for u in troops):
                    continue
                guards = [u for u in active if u["kind"] == "infantry"
                          and rules.distance(rules.pos(u), p) == 1
                          and not rules.bridges.site_at(game, rules.pos(u))
                          and u["order"]["type"] in ("hold", "defend")
                          and any(rules.distance(p, c) == 1 and rules.distance(rules.pos(u), c) == 2
                                  for c in contacts)]
                if not guards:
                    continue
                guard = min(guards, key=lambda u: u["strength"])
                routes = [route(guard, dest) for dest in targets]
                if not any(result and list(p) not in result[1] for result in routes):
                    continue
                assigned[guard["id"]] = dict(unit_id=guard["id"], type="demolish", target=list(p))
                break
        # A concentrated push can overwhelm a roadblock but costs time in the
        # queue. Columns in depth split earlier to get both exits working.
        congestion = {"forward": .15, "interior": .45, "depth": 1, "offensive": .05}[style]
        concentration = None
        if wagons and style != "depth" and main and view["turn"] <= 2:
            # Keep small detachments from peeling off alone into an
            # enemy screen. Rank exits by distance from the depot and
            # known threats, then let a sighted block overrule the plan.
            def exposure(dest):
                return rules.distance(rules.pos(main), dest) + sum(
                    max(0, 8 - rules.distance(dest, c)) for c in contacts)
            concentration = min(targets, key=exposure)
            congestion = .05
        traffic = Counter()
        for u in sorted(active, key=lambda u: (u["order"]["type"] != "exit", -u["strength"], u["id"])):
            uid, order = u["id"], u["order"]
            if uid in assigned:
                continue
            if order["type"] == "exit" and (not order["path"] or
                    not any(tuple(step) in contacts for step in order["path"])):
                assigned[uid] = None
                traffic[tuple(order["target"])] += 1
                continue
            options = []
            for dest in targets:
                result = route(u, dest)
                if result:
                    cost, path = result
                    risk = 22 * sum(tuple(step) in contacts for step in path)
                    if style != "offensive":
                        risk += 4 * sum(any(rules.distance(tuple(step), p) <= 1 for p in contacts)
                                        for step in path)
                    queue = mission.get("passage_ticks", 0) * traffic[dest] * congestion
                    if concentration and dest != concentration:
                        queue += 16
                    if not path:
                        queue = 0
                    options.append((cost + queue + risk, dest, path))
            if options:
                _, dest, path = min(options)
                traffic[dest] += 1
                if path and u["cohesion"] < 40 and view["turn"] < view["scenario"]["max_turns"] - 1:
                    assigned[uid] = dict(unit_id=uid, type="hold")
                elif order["type"] == "exit" and order["path"] == path:
                    assigned[uid] = None
                else:
                    assigned[uid] = dict(unit_id=uid, type="exit", target=list(dest), path=path,
                                         stance="aggressive" if dest in contacts or style == "offensive" or concentration else "balanced")
        return assigned

    # Forward closes the shortest escape corridor from both ends.
    # Interior uses the exposed screen to cover the nearest exit,
    # then brings support up the other road and presses the depot.
    if (wagons and style in ("forward", "interior") and view["turn"] == 1
            and len(targets) >= 2 and len(active) > len(targets)):
        depot = tuple(schedule["target"])
        _, road, _, guard = min((rules.distance(rules.pos(u), p), p, u["id"], u)
                                for u in active for p in targets)
        if style == "forward":
            road = min(targets, key=lambda p: rules.distance(depot, p))
        if rules.pos(guard) != road:
            assigned[guard["id"]] = dict(unit_id=guard["id"], type="attack",
                                          target=list(road), stance="aggressive")
        choices = []
        for u in active:
            if u["id"] in assigned or rules.pos(u) == depot:
                continue
            try:
                path = rules.automatic_path(game, u, depot)
            except rules.RuleError:
                continue
            choices.append((len(path), u["id"], path))
        count = 2 if style == "forward" else 3
        for _, uid, path in sorted(choices)[:count]:
            assigned[uid] = dict(unit_id=uid, type="attack", target=list(depot),
                                 stance="aggressive", path=path)
        if style == "interior":
            road = min((p for p in targets if p != road), key=lambda p: rules.distance(depot, p))
        support = [u for u in active if u["id"] not in assigned]
        relief = [(result[0], u["id"], result[1]) for u in support
                  if (result := route(u, road)) and result[1]]
        if relief:
            _, uid, path = min(relief)
            assigned[uid] = dict(unit_id=uid, type="march", target=list(road), path=path)
        for u in support:
            approach = route(u, depot)
            if u["id"] not in assigned and approach and approach[1]:
                assigned[u["id"]] = dict(unit_id=u["id"], type="attack", target=list(depot),
                                         stance="aggressive", path=approach[1])
        return assigned

    # Put a screen across each road. Support it when there is evidence of a
    # column nearby. The enemy's actual destination and exit log are private.
    # Clear an exposed pocket with spare troops. Keep at least one screen
    # on each occupied road and never detach a lone border guard.
    if rules.rally.enabled(game):
        occupied = Counter(rules.pos(u) for u in troops)
        pinned = {rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)
                  and (c.get("retreating") or any(rules.distance(rules.pos(c), p) <= 2 for p in targets))}
        for p in sorted(pinned):
            if p in targets:
                continue
            options = []
            for troop in active:
                start = rules.pos(troop)
                if (troop["id"] in assigned or troop["cohesion"] < 50 or troop["fatigue"] > 70
                        or (start in targets and occupied[start] <= 1) or rules.distance(p, start) > 4):
                    continue
                approach = route(troop, p)
                if approach and len(approach[1]) <= 4:
                    options.append((approach[0], -troop["strength"], troop["id"], approach[1], start))
            if options:
                _, _, uid, path, start = min(options)
                assigned[uid] = dict(unit_id=uid, type="attack", target=list(p), path=path)
                occupied[start] -= 1
    if schedule.get("kind") == "train" and style == "interior":
        # Once the crossings open bring up a second division on both
        # roads. The first division alone can be pushed off the junction.
        style = "offensive"
    remaining = view["scenario"]["max_turns"] - view["turn"] + 1
    def priority(p):
        if style in ("depth", "interior"):
            # Close the road furthest from friendly support first.
            return -min((rules.distance(p, rules.pos(u)) for u in troops), default=0)
        return min((rules.distance(p, c) for c in contacts), default=0)
    front = sorted(targets, key=priority)
    for dest in front:
        # A screen approaching up the likely escape route can get trapped
        # behind the column. Join the road midway from a flank.
        bypass = set()
        if style == "interior" and view["objectives"]:
            source = max(view["objectives"], key=lambda o: o["points"])
            try:
                corridor = rules.pathfind(game, rules.pos(source), dest, side=view["side"])
                bypass = {rules.pos(source), *map(tuple, corridor[:len(corridor)//2])}
            except rules.RuleError:
                pass
        danger = any(rules.distance(dest, p) <= 3 for p in contacts)
        guard = [u for u in troops if rules.pos(u) == dest and u["id"] not in assigned]
        reinforce = danger or style in ("depth", "offensive")
        need = min(2 if reinforce else 1, len(troops) // len(targets))
        for u in guard:
            if not u["engaged"]:
                assigned[u["id"]] = dict(unit_id=u["id"], type="defend" if danger else "hold")
        for _ in range(need - len(guard)):
            choices = []
            for u in active:
                uid, order = u["id"], u["order"]
                if uid in assigned or rules.pos(u) in targets or u["cohesion"] < 40:
                    continue
                result = route(u, dest, bypass)
                if not result:
                    continue
                cost, path = result
                if cost > remaining * view["scenario"]["turn_hours"] * 60 // view["scenario"]["tick_minutes"]:
                    continue
                continuing = order["target"] == list(dest) and order["path"] == path
                rank = cost - 8 * continuing - 3 * (u["kind"] == "cavalry") - u["strength"] / 40
                choices.append((rank, uid, path, continuing))
            if choices:
                _, uid, path, continuing = min(choices)
                kind = "attack" if dest in contacts else "march"
                assigned[uid] = None if continuing else dict(unit_id=uid, type=kind, target=list(dest), path=path)
    return assigned
