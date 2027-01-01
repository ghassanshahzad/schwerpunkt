"""Compare staging sites with the same reports, routes and costs as the player."""
from . import bridges, depots, engine as rules, logistics, supply


def projected(game, view, orders):
    """Approximate positions if current columns approach their objectives."""
    contacts = {rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)
                and not c.get("retreating")}
    horizon = view["scenario"]["turn_hours"]*60
    minutes = view["scenario"]["tick_minutes"]
    tiles,roads = rules.maps(game)
    changes = {o["unit_id"]:o for o in orders}
    troops = []
    for u in view["units"]:
        if not rules.alive(u) or not rules.regular(u):
            continue
        order = changes.get(u["id"],u.get("courier",u)["order"])
        if (u["engaged"] or u.get("condition")
                or order["type"] not in ("march","attack","probe","retreat","exit")):
            troops.append(u)
            continue
        # A continuing column already has its remaining route and command
        # delay. Reissuing its order here could reject a now exhausted march.
        if u["id"] in changes:
            _,order = rules.validate_order(game,view["side"],order)
        wait = max(0,u["cooldown"]-1)+order.get("command_wait",0)
        start,route,_ = rules.couriers.forecast(game,u,order,tiles,roads)
        ticks,end,*_ = rules.march.estimate(game,start,route,tiles,roads,wait)
        if order["type"]=="exit" and ticks*minutes<=horizon:
            continue
        unit = u.copy()
        troops.append(unit)
        if not order["path"]:
            continue
        # Very distant objectives are speculative. Use this turn's stop.
        p = tuple(end if ticks*minutes>2*horizon or order["type"]=="exit" else order["path"][-1])
        if p in contacts:
            line = [rules.pos(u),*map(tuple,order["path"])]
            p = line[max(0,line.index(p)-1)]
        unit["q"],unit["r"] = p
    return troops,contacts


def advise(game, side, orders=(), *, view=None):
    """Stress the projected line under battle demand. Never issue an order here."""
    if "field_depot" not in game["scenario"]:
        return None
    if view is None:
        view = rules.observation(game,side)
    d = view["depot"]
    if not d["loads"] or d["pending"] or view["phase"]!="planning" or game["committed"][side]:
        return None
    sc = view["scenario"]
    horizon = sc["turn_hours"]*60
    remaining = horizon*(sc["max_turns"]-view["turn"]+1)
    if d["phase"] not in ("open","base"):
        # A delayed convoy keeps its route unless a reported detour is available.
        if d["delay"] and d["path"]:
            order = dict(type="stage",target=d["path"][-1])
            try:
                plan = depots.preview(game,side,order)
            except rules.RuleError:
                return None
            if plan["path"]!=d["path"] and plan["minutes"]<remaining:
                return dict(order=order,reason="detour")
        return None

    own,enemy = projected(game,view,orders)
    if not own:
        return None
    network = supply.Network(game)
    screen = {rules.pos(u) for u in own if rules.rally.projects(u)}
    blocked = network.obstacles(screen,enemy,bridges.repairs(game,side))
    battle = {u["id"]:"battle" for u in own}
    def assess(site):
        return network.plan(side,own,blocked,battle,site=site)

    # The supply tree is reconstructed from the side's current reports.
    direct,trees = assess(None)
    candidates = set()
    for u in own:
        uid = u["id"]
        if direct[uid]["received"]>=direct[uid]["used"] or u.get("condition"):
            continue
        p = rules.pos(u)
        tree = trees.get(uid,{})
        # Consider the formation and the nearby road back to its source.
        while p is not None:
            if rules.distance(p,rules.pos(u))*sc["hex_km"]>sc["field_depot"]["range_km"]:
                break
            if p not in blocked and network.tiles[p]["terrain"]!="ford":
                candidates.add(p)
            p = tree.get(p)
    if not candidates:
        return None

    def benefit(site):
        rates,_ = assess(site)
        recipients = [u for u in own if rates[u["id"]].get("field")]
        loads = sum(rates[u["id"]]["field"]*logistics.load_weight(sc,u) for u in recipients)
        return loads,len(recipients)

    current = tuple(d["at"]) if d["at"] else None
    keep = benefit(current)[0] if current else 0
    # Gates are targets for interception. Keep the reserve off the exit
    # itself, even if that happens to be the nearest permanent source.
    gates = {rules.pos(g) for g in sc.get("breakout",{}).get("exits",[])}
    best = None
    for site in sorted(candidates-gates):
        if site==current:
            continue
        gain,count = benefit(site)
        if gain<=0:
            continue
        if current and gain < sc["field_depot"]["dispatch"]/4:
            continue
        # Allow some slack before closing a working depot for a marginal move.
        if current and gain <= keep*1.5:
            continue
        order = dict(type="stage",target=list(site))
        try:
            plan = depots.preview(game,side,order)
        except rules.RuleError:
            continue
        minutes = plan["minutes"]
        if minutes >= remaining or minutes>2*horizon:
            continue
        # Prefer a sheltered site. Avoid a known enemy approach even if
        # the troops projected to be there would eventually screen it.
        nearest = min((rules.distance(site,p)*sc["hex_km"] for p in enemy),default=999)
        if nearest<=sc["hex_km"] or (nearest<=2*sc["hex_km"] and site not in screen):
            continue
        # A long journey gives a reported enemy more time to intervene.
        # Prefer a rearward site when both could serve the same column.
        risk = max(0,1-nearest/sc["field_depot"]["range_km"])
        effective = min(gain,d["loads"]/sc["turn_hours"])
        value = effective/(1+minutes/(2*horizon)+risk*(1+minutes/horizon))
        if current and value<=keep:
            continue
        key = value,-minutes
        if best is None or key>best[0]:
            order["source"] = plan["source"]
            best = key,dict(order=order,reason="shortfall",formations=count,loads_per_hour=round(gain,2))
    return best[1] if best else None


def raid(game, view, mobile, obstacles, claimed):
    """Use a spare local formation against a sighted, unguarded depot."""
    report = view.get("enemy_depot")
    if not report or not report["open"]:
        return None
    dest = tuple(report["at"])
    if dest in obstacles or claimed[dest]:
        return None
    danger = [rules.pos(c) for c in view["contacts"] if c["current"] and rules.regular(c)
              and not c.get("retreating")]
    if any(rules.distance(dest,p)<=1 for p in danger):
        return None
    options = []
    for u in mobile:
        here = rules.pos(u)
        if (u["cohesion"]<55 or u["fatigue"]>=65 or u["cooldown"] or u.get("supply",100)<30
                or not 0<rules.distance(here,dest)<=2):
            continue
        try:
            path = rules.pathfind(game,here,dest,avoid=obstacles,unit=u)
        except rules.RuleError:
            continue
        if len(path)>2:
            continue
        order = dict(unit_id=u["id"],type="march",target=list(dest),path=path)
        route = rules.preview_route(game,view["side"],order)
        if route["minutes"]<=view["scenario"]["turn_hours"]*60:
            options.append((route["minutes"],u["id"],order))
    return min(options)[-1] if options else None
