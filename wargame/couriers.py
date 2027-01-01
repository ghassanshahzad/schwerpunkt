"""One replacement instruction per marching formation, on the friendly clock."""
from . import bridges, campaign, engine as rules, march, travel

ROUTES = {"march","attack","probe","exit"}


def continues(game, unit, order):
    active = unit["order"]
    return (game["scenario"].get("couriers") and order.get("command_wait")
            and order["type"] in ROUTES and active["type"] in ROUTES and active["path"]
            and not unit.get("condition") and not unit["cooldown"]
            and not rules.engagement_of(game,unit["id"]))


def send(game, unit, order):
    unit.pop("courier",None)
    if not continues(game,unit,order):
        return False
    unit["courier"] = dict(origin=list(rules.pos(unit)),order=order)
    return True


def reconnect(game, unit, order, origin):
    """Preserve the plotted route. Rejoin downstream or return to the junction."""
    here = list(rules.pos(unit))
    route = order["path"]
    if here == origin:
        return route
    if here in route:
        return route[route.index(here)+1:]
    # The original route can contain an explicit waypoint. Don't silently
    # substitute a shortcut across a river or through a different pass.
    return rules.automatic_path(game,unit,tuple(origin)) + route


def forecast(game, unit, order, tiles, roads):
    """Project old steps during transmission using clear passage and known damage."""
    if not continues(game,unit,order):
        return unit,order,{}
    projected = unit.copy()
    active = unit["order"]
    delay = order["command_wait"]
    left = max(0,delay-active.get("command_wait",0))
    pace = .5 if campaign.night(game) else 1
    managed = game["scenario"].get("endurance") and rules.regular(unit)
    forced = active.get("forced",False)
    closed = bridges.repairs(game,unit["side"])
    credit = active["progress"]
    travelled = []
    for index,step in enumerate(active["path"]):
        if not left or tuple(step) in closed:
            break
        work = rules.edge_cost(tiles,roads,rules.pos(projected),tuple(step),rules.road_ticks(game,unit))
        if managed:
            work = march.work(game["scenario"],work,projected["fatigue"],forced,tiles[tuple(step)]["terrain"]=="ford")
        if index==0:
            work = active.get("step_work",work)
        while left and credit+travel.EPSILON<work:
            if managed:
                march.exert(projected,forced,1)
            credit += pace
            left -= 1
        if credit+travel.EPSILON<work:
            break
        if index==0 and active.get("control_wait"):
            left -= active["control_wait"]
            if left < 0:
                break
        if index==len(active["path"])-1 and active.get("attack_tick",0)>delay:
            break
        credit = max(0,credit-work) if "travel" in game["scenario"] else 0
        projected["q"],projected["r"] = step
        travelled.append(step)
    path = reconnect(game,projected,order,list(rules.pos(unit)))
    return projected,dict(order,path=path),dict(receipt=list(rules.pos(projected)),movement=travelled+path)


def deliver(game):
    """The current half hour belongs to the old order, including combat contact."""
    for unit in game["units"].values():
        message = unit.get("courier")
        if not message:
            continue
        order = message["order"]
        order["command_wait"] -= 1
        side = unit["side"]
        here = rules.pos(unit)
        if (not rules.alive(unit) or unit.get("condition") or unit["cooldown"]
                or rules.engagement_of(game,unit["id"])):
            text = "replacement cancelled in contact or retreat"
        elif order["command_wait"]:
            continue
        else:
            del order["command_wait"]
            try:
                order["path"] = reconnect(game,unit,order,message["origin"])
            except rules.RuleError:
                unit["order"] = rules.hold()
                text = "cannot rejoin the ordered route, holding"
            else:
                unit["order"] = order if order["path"] or order["type"]=="exit" else rules.hold()
                text = f'received {order["type"]} to {order["target"][0]},{order["target"][1]}'
        del unit["courier"]
        rules.event(game,[side],f'{unit["name"]} · {text} at {here[0]},{here[1]}.',"orders",here)


def validate(game, unit, tiles, roads):
    if "courier" not in unit:
        return
    m = unit["courier"]
    fail = rules.RuleError("Invalid replacement order in transit.")
    if (not game["scenario"].get("couriers") or unit["id"] not in game["units"]
            or not isinstance(m,dict) or set(m)!={"origin","order"}):
        raise fail
    order = m["order"]
    if (not isinstance(order,dict)
            or set(order)-{"type","stance","target","path","progress","command_wait","forced","attack_tick"}
            or order["type"] not in ROUTES or order["stance"] not in rules.STANCES
            or (not rules.regular(unit) and order["type"] in ("attack","probe"))
            or type(order["command_wait"]) is not int or not 0<order["command_wait"]<=len(game["units"])*game["scenario"].get("command_delay_ticks",1)
            or order["progress"]!=0 or not isinstance(order["path"],list)
            or len(order["path"])>2*len(tiles)):
        raise fail
    rules.check_attack_time(game,order)
    march.check_pace(game,unit,order["type"],order.get("forced",False))
    prev = rules.point(m["origin"])
    if tiles.get(prev,{}).get("terrain") not in rules.COST:
        raise fail
    for step in order["path"]:
        node = rules.point(step)
        if node not in tiles or rules.edge_cost(tiles,roads,prev,node) is None:
            raise fail
        prev = node
    if prev!=rules.point(order["target"]):
        raise fail
    if order["type"]=="exit":
        rules.breakout.check(game,unit,prev)
