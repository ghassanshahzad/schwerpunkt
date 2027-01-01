"""One finite army reserve. Its wagons have no sight, control or combat power."""
import copy
from math import isfinite

from . import bridges, campaign, engine as rules, logistics, traffic, travel


def initialise(game):
    sc = game["scenario"]
    if "field_depot" not in sc:
        return
    cfg = sc["field_depot"]
    if (not isinstance(cfg,dict) or not {"logistics","travel"} <= sc.keys()
            or set(cfg) != {"loads","handling_minutes","range_km","dispatch"}
            or any(type(cfg[k]) is not int or cfg[k]<=0 for k in ("loads","handling_minutes"))
            or cfg["handling_minutes"] % sc["tick_minutes"]
            or any(type(cfg[k]) not in (int,float) or not isfinite(cfg[k]) or cfg[k]<=0
                   for k in ("range_km","dispatch"))):
        raise rules.RuleError("Field depots need physical travel, freight and positive stock, handling, range and dispatch.")
    queue = {"queue":0} if "road_use" in sc else {}
    game["depots"] = {side:dict(at=None, phase="base", loads=cfg["loads"], used=0, lost=0,
                                 path=[], progress=0, delay=False, pending=None, **queue) for side in rules.SIDES}


def handling(sc):
    return sc["field_depot"]["handling_minutes"] // sc["tick_minutes"]


def duration(game, train, source, path, tiles, roads):
    """Clear passage from the planning boundary. Replotting discards road progress."""
    work = handling(game["scenario"])
    elapsed = 0 if train["phase"]=="moving" else campaign.elapsed(game,work)
    prev,credit = source,0
    for step in path:
        p = tuple(step)
        effort = rules.edge_cost(tiles,roads,prev,p)
        elapsed, credit = travel.timetable(game,effort,elapsed,credit)
        prev = p
    return campaign.elapsed(game,work,elapsed) * game["scenario"]["tick_minutes"]


def reported_obstacles(game, side):
    from .supply import Network
    friendly = {rules.pos(u) for u in game["units"].values() if u["side"]==side
                and rules.alive(u) and rules.rally.projects(u)}
    enemy = {rules.pos(c) for c in game["contacts"][side].values()
             if c["current"] and rules.regular(c) and not c.get("retreating")}
    return Network.obstacles(friendly,enemy,bridges.repairs(game,side))


def coverage(network, side, blocked, target):
    tree = network._tree(side,blocked,field=tuple(target))
    return [list(p) for p in sorted(tree)]


def survey(game, side, order):
    """Forecast a change without reserving loads or transport."""
    from .supply import Network
    plan = preview(game,side,order)
    area = coverage(Network(game),side,reported_obstacles(game,side),plan["target"])
    return dict(plan,coverage=area)


def preview(game, side, order):
    """Use reports only. The army can choose a source on its first dispatch."""
    if "depots" not in game or side not in rules.SIDES:
        raise rules.RuleError("No field depot in this operation.")
    train = game["depots"][side]
    if not train["loads"]:
        raise rules.RuleError("The field reserve is exhausted or lost.")
    if (not isinstance(order,dict) or order.get("type")!="stage"
            or order.keys()-{"type","source","target","via"}):
        raise rules.RuleError("Choose a field depot destination.")
    target = rules.point(order.get("target"))
    tiles,roads = rules.maps(game)
    if tiles.get(target,{}).get("terrain") not in set(rules.COST)-{"ford"}:
        raise rules.RuleError("Choose passable ground away from the crossing itself.")
    if train["phase"]=="open" and target==tuple(train["at"]):
        raise rules.RuleError("The field depot is already open there.")
    starts = [train["at"]] if train["at"] else game["scenario"]["supply"][side]
    if "source" in order:
        source = rules.point(order["source"])
        if list(source) not in starts:
            raise rules.RuleError("Choose an available friendly source.")
        starts = [list(source)]
    via = [rules.point(order["via"])] if "via" in order else []
    blocked = reported_obstacles(game,side)
    choices = []
    for start in starts:
        p = tuple(start)
        if any(q in blocked for q in [p,*via,target]):
            continue
        steps = []
        try:
            for dest in [*via,target]:
                steps.extend(rules.pathfind(game,p,dest,avoid=blocked,side=side))
                p = dest
        except rules.RuleError:
            continue
        minutes = duration(game,train,tuple(start),steps,tiles,roads)
        choices.append((minutes,start,steps))
    if not choices:
        raise rules.RuleError("No reported open route. Screen the road or choose a different position.")
    minutes,source,path = min(choices)
    return dict(source=list(source),path=path,target=list(target),minutes=minutes)


def validate_path(tiles, roads, start, steps):
    if not isinstance(steps,list) or len(steps)>2*len(tiles):
        raise rules.RuleError("Invalid wagon route.")
    p = rules.point(start)
    if tiles.get(p,{}).get("terrain") not in rules.COST:
        raise rules.RuleError("Invalid wagon position.")
    for step in steps:
        dest = rules.point(step)
        if rules.edge_cost(tiles,roads,p,dest) is None:
            raise rules.RuleError("Invalid wagon step.")
        p = dest
    if tiles[p]["terrain"]=="ford":
        raise rules.RuleError("A field depot cannot open on a crossing.")
    return p


def validate(game, tiles, roads):
    sc = game["scenario"]
    if "field_depot" not in sc:
        if "depots" in game:
            raise rules.RuleError("Unexpected field depot state.")
        return
    template = dict(scenario=sc)
    initialise(template)
    if not isinstance(game.get("depots"),dict) or set(game["depots"])!=set(rules.SIDES):
        raise rules.RuleError("Missing field depot.")
    for side,d in game["depots"].items():
        start = template["depots"][side]
        if not isinstance(d,dict) or set(d)!=set(start):
            raise rules.RuleError("Invalid field depot record.")
        if (any(type(d[k]) not in (int,float) or not isfinite(d[k]) or d[k]<0
                for k in ("loads","used","lost","progress"))
                or abs(d["loads"]+d["used"]+d["lost"]-start["loads"])>1e-7):
            raise rules.RuleError("Field depot stock does not balance.")
        phase = d["phase"]
        queue = d.get("queue",0)
        if type(queue) is not int or queue<0 or (queue and (phase!="moving" or d["delay"])):
            raise rules.RuleError("Invalid wagon traffic delay.")
        if (phase not in ("base","packing","moving","unloading","open","lost","empty")
                or type(d["delay"]) is not bool or (phase=="lost")!=bool(d["lost"])
                or (phase in ("empty","lost"))!=bool(d["loads"]==0)
                or (phase=="base")!=(d["at"] is None)
                or (phase=="moving" and not d["path"])
                or (phase not in ("moving","packing") and d["path"]!=[])
                or (phase in ("base","lost","empty") and d["delay"])):
            raise rules.RuleError("Invalid field depot phase.")
        if phase=="base":
            if d["used"] or d["progress"]:
                raise rules.RuleError("A reserve at base must be intact.")
        else:
            if phase=="lost":
                if tiles.get(rules.point(d["at"]),{}).get("terrain") not in rules.COST:
                    raise rules.RuleError("Invalid loss location.")
            else:
                validate_path(tiles,roads,d["at"],d["path"])
            if phase=="moving":
                limit = rules.edge_cost(tiles,roads,tuple(d["at"]),tuple(d["path"][0]))
            elif phase in ("packing","unloading"):
                limit = handling(sc)
            else:
                limit = 0
            if d["progress"] and d["progress"]>=limit:
                raise rules.RuleError("Invalid wagon progress.")
        order = d["pending"]
        if order is not None:
            starts = [d["at"]] if d["at"] else sc["supply"][side]
            if (not d["loads"] or not isinstance(order,dict)
                    or set(order)!={"source","path","minutes","target"} or order["source"] not in starts
                    or validate_path(tiles,roads,order["source"],order["path"])!=rules.point(order["target"])
                    or type(order["minutes"]) is not int or order["minutes"]!=duration(
                        game,d,tuple(order["source"]),order["path"],tiles,roads)):
                raise rules.RuleError("Invalid field depot instruction.")


def remaining(game, d, network):
    """Assume passage is clear from this interval forward."""
    tick = game["tick"] if game["phase"]=="resolving" else 0
    sc = game["scenario"]
    elapsed = tick
    work = handling(sc)
    if d["phase"]=="packing":
        elapsed,_ = travel.timetable(game,work-d["progress"],elapsed,0)
    progress = d["progress"] if d["phase"]=="moving" else 0
    p = tuple(d["at"])
    for step in d["path"]:
        dest = tuple(step)
        effort = rules.edge_cost(network.tiles,network.roads,p,dest)
        elapsed,progress = travel.timetable(game,effort,elapsed,progress)
        p = dest
    left = work-d["progress"] if d["phase"]=="unloading" else work
    done,_ = travel.timetable(game,left,elapsed,0)
    return (done-tick)*sc["tick_minutes"]


def report(game, side, visible, network, blocked):
    if "depots" not in game:
        return {}
    data = {"depot":copy.deepcopy(game["depots"][side])}
    d = data["depot"]
    if d["pending"]:
        d["coverage"] = coverage(network,side,blocked,d["pending"]["target"])
    elif d["at"] and d["loads"]:
        target = d["path"][-1] if d["path"] else d["at"]
        d["coverage"] = coverage(network,side,blocked,target)
    if d["phase"] in ("moving","unloading","packing"):
        d["minutes"] = remaining(game,d,network)
    other = game["depots"][rules.enemy(side)]
    if other["at"] and other["loads"] and tuple(other["at"]) in visible:
        data["enemy_depot"] = dict(at=list(other["at"]), open=other["phase"]=="open")
    return data


def note(game, side, text):
    rules.event(game,[side],text,"supply",game["depots"][side]["at"])


def advance(game, side, blocked, occupied, tiles, roads):
    """After combat, check the current site first. A cut behind the train is harmless."""
    d = game["depots"][side]
    queued = d.get("queue",0)
    if queued:
        d["queue"] = 0
    order = d["pending"]
    if order:
        queued = 0
        d.update(at=order["source"], path=order["path"], progress=0, delay=False, pending=None,
                 phase="packing" if d["phase"]!="moving" else "moving" if order["path"] else "unloading")
        note(game,side,"Field reserve ordered to %d,%d." % tuple(order["target"]))
    if not d["at"] or not d["loads"]:
        return
    here = tuple(d["at"])
    if here in occupied:
        d.update(lost=d["loads"],loads=0,phase="lost",progress=0,path=[],delay=False)
        note(game,side,"Field reserve overrun. Remaining loads lost.")
        rules.event(game,[rules.enemy(side)],"Enemy field reserve overrun.","supply",here)
        return
    phase = d["phase"]
    moving = phase=="moving"
    step = tuple(d["path"][0]) if moving else here
    wait = here in blocked or step in blocked
    if wait != d["delay"]:
        d["delay"] = wait
        note(game,side,"Field reserve interrupted." if wait else "Field reserve clear to operate.")
    if wait or phase=="open":
        return
    work = rules.edge_cost(tiles,roads,here,step) if moving else handling(game["scenario"])
    pace = .5 if campaign.night(game) else 1
    if d["progress"]+pace+travel.EPSILON < work:
        d["progress"] += pace
        return
    if moving:
        if traffic.wagon_waits(game,side,here,step,tiles,roads):
            if not queued:
                note(game,side,"Wagons waiting behind friendly traffic at %d,%d." % step)
            d["queue"] = queued+1
            return
        if queued:
            note(game,side,"Wagons resumed after %d minutes in the queue." %
                 (queued*game["scenario"]["tick_minutes"]))
        d["progress"] += pace
        d["at"] = d["path"].pop(0)
        d["progress"] = max(0,round(d["progress"]-work,8))
        if d["path"]:
            return
    d["progress"] = 0
    if phase=="unloading":
        d["phase"] = "open"
        note(game,side,"Field depot open for issue.")
    else:
        d["phase"] = "moving" if d["path"] else "unloading"


def issue(network, side, units, blocked, rates, spare, local, *, spend, site=...):
    """Fill consumption gaps only. The last mile shares remaining transport."""
    game,sc = network.game,network.scenario
    d = game["depots"][side]
    if site is ...:
        if d["phase"]!="open" or d["pending"]:
            return
        site = d["at"]
    if site is None or not d["loads"]:
        return
    cfg = sc["field_depot"]
    source = tuple(site)
    tree = network._tree(side,blocked,field=source)
    hours = sc["tick_minutes"]/60
    requests,routes,weights = {},{},{}
    # The stock constraint charges goods. Dispatch also charges round-trip distance.
    stock = ("stock",source)
    capacity = {stock:d["loads"]/hours, ("depot",source):cfg["dispatch"]}
    for unit in units:
        uid = unit["id"]
        gap = max(0,rates[uid]["used"]-rates[uid]["received"])
        if not gap or rules.pos(unit) not in tree:
            continue
        route = logistics.resources(unit,tree,network.roads,network.crossings,sc)
        for k in route:
            if k not in capacity:
                capacity[k] = spare.get(k,local.get(k,sc["logistics"]["capacity"][k[0]]))
        weight = logistics.load_weight(sc,unit)
        route[stock] = weights[uid] = weight
        routes[uid],requests[uid] = route,gap
    if not routes:
        return
    served,_ = logistics.distribute(requests,routes,capacity)
    for uid,amount in served.items():
        if amount>0:
            rates[uid]["field"] = round(amount,6)
            rates[uid]["received"] = round(rates[uid]["received"]+amount,6)
    if spend:
        debit = sum(served[uid]*weights[uid] for uid in served)*hours
        d["loads"] = round(max(0,d["loads"]-debit),6)
        d["used"] = round(cfg["loads"]-d["loads"],6)
        if not d["loads"]:
            d["phase"] = "empty"
            note(game,side,"Field reserve exhausted.")
