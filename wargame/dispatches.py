"""Operational orders for guarding or interrupting scheduled departures."""
from . import engine as rules, operations


def available(units):
    return [u for u in units if u["cohesion"]>=45 and u["fatigue"]<75 and not u["cooldown"]
            and u.get("supply",100)>=30]


def reported(view):
    return {rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)
            and not c.get("retreating")}


def departures(mission, turn):
    return [(t,tuple(p)) for t,p in zip(mission["turns"],mission["posts"]) if t>=turn]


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
    remaining = departures(mission,turn)
    if not remaining:
        return {}
    side = view["side"]
    deadline,post = remaining[0]
    later = list(dict.fromkeys(p for _,p in remaining if p!=post))
    style = plan["doctrine"]
    hostile = reported(view)
    held = {rules.pos(o) for o in view["objectives"] if operations.believed_owner(o)==side}
    ready = available(units)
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


def defence_schedule(view, plan):
    """Find the receiving army's public deadlines still in play."""
    mission = view["scenario"].get("relief",{})
    if ("posts" not in mission or mission["side"]!=view["side"]
            or plan["phase"]=="resupply" or "breakout" in view["scenario"]):
        return []
    return departures(mission,view["turn"])


def protect(game, view, plan, schedule, units, obstacles, claimed):
    """Post infantry ahead of departures and hold a mobile local reserve."""
    out = {}
    if not schedule:
        return out
    side = view["side"]
    ready = available(units)
    horizon = view["scenario"]["turn_hours"]*60
    reports = reported(view)
    posts = list(dict.fromkeys(p for t,p in schedule))
    style = plan["doctrine"]
    held = {rules.pos(u) for u in view["units"] if rules.regular(u) and rules.alive(u)}

    def assign(post, backup=False):
        if claimed[post] >= (rules.STACK_LIMIT if backup else 1):
            return
        due = [t for t,p in schedule if p==post]
        under_attack = any(rules.distance(post,p)<=1 for p in reports)
        candidates = []
        for u in ready:
            uid = u["id"]
            if uid in out:
                continue
            here = rules.pos(u)
            if here==post:
                out[uid] = dict(type="defend",unit_id=uid)
                claimed[post] += 1
                return
            try:
                route = rules.pathfind(game,here,post,avoid=obstacles,unit=u)
            except rules.RuleError:
                continue
            goal = list(post)
            typ = "attack" if post in reports else "march"
            packet = dict(unit_id=uid,type=typ,target=goal,path=route)
            estimate = rules.preview_route(game,side,packet)["minutes"]
            if estimate > (due[-1]-view["turn"]+1)*horizon:
                continue
            waiting = (backup and post in held and not under_attack and post!=posts[0]
                       and "reserve_ticks" in view["scenario"] and estimate<horizon)
            if waiting and not u["order"].get("relieving"):
                packet.update(type="reserve",watch="approach")
            same = u["order"]["type"]==packet["type"] and u["order"]["path"]==route
            # Keep a march in progress. Give slower infantry time to reach
            # the rear before spending the more flexible mounted reserve.
            priority = estimate - (2*horizon if same else 0)
            if (u["kind"]=="cavalry" and not under_attack and not backup
                    and style in ("interior","forward")):
                priority += min(5,due[0]-view["turn"])*horizon
            candidates.append((priority,uid,None if same else packet))
        if candidates:
            _,uid,order = min(candidates)
            out[uid] = order
            claimed[post] += 1

    assign(posts[0])
    if sum(p==posts[0] for t,p in schedule)>1 or any(rules.distance(posts[0],p)<=2 for p in reports):
        assign(posts[0],True)
    for post in posts[1:]:
        assign(post)
    if len(posts)>1:
        assign(posts[1],True)
    if len(posts)>2 and style=="depth":
        assign(posts[-1],True)
    return out
