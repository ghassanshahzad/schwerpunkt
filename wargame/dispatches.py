"""Operational orders for an army trying to interrupt scheduled departures."""
from . import engine as rules, operations


def columns(game, view, plan, units, obstacles, claimed):
    """Commit a local assault group and send horse ahead of a moving deadline.

    Work solely from the published stations, today's visible defences,
    friendly status and routes returned by the standard pathfinder.
    """
    mission = view["scenario"].get("relief",{})
    if ("posts" not in mission or mission["side"]==view["side"] or plan.get("protect")
            or plan["phase"]=="resupply" or "breakout" in view["scenario"]):
        return {}
    turn = view["turn"]
    remaining = [(t,tuple(p)) for t,p in zip(mission["turns"],mission["posts"]) if t>=turn]
    if not remaining:
        return {}
    side = view["side"]
    deadline,post = remaining[0]
    later = list(dict.fromkeys(p for _,p in remaining if p!=post))
    style = plan["doctrine"]
    hostile = {rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)
               and not c.get("retreating")}
    held = {rules.pos(o) for o in view["objectives"] if operations.believed_owner(o)==side}
    ready = [u for u in units if u["cohesion"]>=45 and u["fatigue"]<75 and not u["cooldown"]
             and u.get("supply",100)>=30]
    horizon = view["scenario"]["turn_hours"]*60
    tick = view["scenario"]["tick_minutes"]
    out = {}

    def prepare(u,goal,avoid):
        if rules.pos(u)==goal:
            return None
        try:
            route = rules.pathfind(game,rules.pos(u),goal,avoid=avoid,unit=u)
        except rules.RuleError:
            return None
        packet = dict(unit_id=u["id"],type="attack",target=list(goal),path=route)
        estimate = rules.preview_route(game,side,packet)
        estimate["approach"] = tuple(route[-2]) if len(route)>1 else rules.pos(u)
        return estimate

    def send(u,goal,route,stance,arrival=None):
        uid = u["id"]
        packet = dict(unit_id=uid,type="attack",target=list(goal),stance=stance,path=route["path"])
        if arrival is not None:
            packet["attack_tick"] = arrival
        same = all(packet[k]==u["order"].get(k) for k in ("type","path","stance"))
        out[uid] = None if same and not arrival else packet
        claimed[goal] += 1

    # A light column can threaten the rear before the line retires.
    # Avoid passing through a known enemy even if this leaves a longer road.
    raids = []
    if len(ready)>=2 and later:
        for u in ready:
            if u["kind"]!="cavalry":
                continue
            for goal in later:
                if goal in held or goal in hostile or claimed[goal]:
                    continue
                route = prepare(u,goal,obstacles | {post})
                if not route:
                    continue
                due = next(t for t,p in remaining if p==goal)
                if route["minutes"]>(due-turn+1)*horizon:
                    continue
                danger = sum(any(rules.distance(tuple(step),p)<=1 for p in hostile) for step in route["path"])
                same = u["order"]["target"]==list(goal)
                priority = route["minutes"]/60 + 8*danger - 18*same
                if goal==later[-1]:
                    priority -= 32 if style in ("depth","offensive") else 16
                raids.append((priority,u["id"],goal,u,route))
    if raids:
        _,_,goal,horse,route = min(raids,key=lambda r:r[:3])
        send(horse,goal,route,"balanced")

    if post in held:
        return out
    # Waiting for the objective to come into sight wastes an entire
    # interval at the station. Approach already ordered to attack.
    candidates, routes = [], {}
    for u in ready:
        if u["id"] in out:
            continue
        route = prepare(u,post,obstacles)
        if route is None:
            continue
        if route["minutes"] > (deadline-turn+1)*horizon:
            continue
        routes[u["id"],post] = route
        priority = route["minutes"] - (180 if u["order"]["target"]==list(post) else 0)
        candidates.append((priority,u["id"],u))
    capacity = max(0,rules.STACK_LIMIT-claimed[post])
    team = [x[2] for x in sorted(candidates)[:capacity]]
    arrival = None
    if len(team)==2 and post in hostile:
        operations.flank_route(game,*team,post,obstacles,routes,horizon-2*tick)
        latest = max(routes[u["id"],post]["minutes"] for u in team)
        if latest<=horizon-2*tick:
            arrival = latest//tick
    for unit in team:
        send(unit,post,routes[unit["id"],post],"aggressive",arrival)
    # When a station must stay supplied, cover a likely line of
    # communication instead of stacking a third assault on the same edge.
    if (len(remaining)>1 and remaining[1][1]==post and len(team)==2
            and style in ("forward","interior") and len(ready)>=5):
        screen = interdict(game,view,post,[u for u in ready if u["id"] not in out],
                           obstacles,(deadline-turn+1)*horizon)
        if screen:
            unit,p,route = screen
            if p==rules.pos(unit):
                out[unit["id"]] = dict(unit_id=unit["id"],type="defend")
            else:
                send(unit,p,route,"balanced")
    return out


def interdict(game, view, post, troops, obstacles, window):
    """Estimate the last leg of dispatch from public depots and friendly reports.

    Interdiction can fail because of escorts or alternative routes. No private
    route, inventory, delivery result or enemy order enters this calculation.
    """
    if not troops or "supply" not in view["scenario"]:
        return None
    side = view["side"]
    tiles,roads = rules.maps(game)
    routes = []
    for base in view["scenario"]["supply"][rules.enemy(side)]:
        if tuple(base)==post:
            return None
        try:
            path = [tuple(base),*map(tuple,rules.pathfind(game,tuple(base),post,side=side))]
        except rules.RuleError:
            continue
        cost = sum(rules.edge_cost(tiles,roads,a,b) for a,b in zip(path,path[1:]))
        routes.append((cost,path))
    if not routes:
        return None
    # A road guard can screen the receiving town itself. Get behind it.
    leg = min(routes)[1][-2]
    points = [p for p in (leg,*rules.neighbors(leg))
              if p!=post and p not in obstacles and tiles.get(p,{}).get("terrain") in rules.COST]
    best = None
    for unit in troops:
        start = rules.pos(unit)
        for p in points:
            if rules.distance(start,p)*min(tiles.costs.values())*view["scenario"]["tick_minutes"]>window:
                continue
            if p==start:
                return unit,p,None
            try:
                path = rules.pathfind(game,start,p,avoid=obstacles|{post},unit=unit)
            except rules.RuleError:
                continue
            route = rules.preview_route(game,side,dict(unit_id=unit["id"],type="attack",target=list(p),path=path))
            if route["minutes"]>window:
                continue
            weight = route["minutes"] - 90*(p==leg) - 180*(unit["order"]["target"]==list(p))
            key = weight,unit["id"],p
            if best is None or key<best[0]:
                best = key,(unit,p,route)
    return best[1] if best else None
